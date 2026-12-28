"""Stanford GNSS interference (rfi.stanford.edu): daily heatmaps and context table.

Licence: CC BY-NC 4.0. One file per day, `jamming/YYYY/MM/DD/heatmap.json`,
for the whole world. The fetch trusts the system roots and always checks the
certificate and the host name. The server compresses only with brotli, so the fetch asks for it and keeps the body as sent.

The raw store keeps the brotli bytes, but its manifest holds the SHA-256 of the
decoded file. So `records.lineage` gets the decoded files (`decoded_files`), not
the stored bytes, and the `sha256` of the lineage is the hash of the decoded
file, not of the file at `path`.
"""

import functools
import http.client
import io
import json
import logging
import ssl
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from typing import Any, NamedTuple, override

import pandas as pd
import pyarrow as pa

from tracker import clock
from tracker.errors import UserError
from tracker.http import TIMEOUT, USER_AGENT
from tracker.layout import month_path
from tracker.records import (
    check_in_manifest,
    clean_files,
    commit_clean,
    downloading,
    lineage,
)
from tracker.sources.base import ContextSource, translatable
from tracker.store import MAX_FILES_PER_COMMIT, Payload, Store, StoreError
from tracker.summary import section, write_summary

logger = logging.getLogger(__name__)

SOURCE = "stanford"
TABLE = "gnss_interference"
"""Folder of the month files in the published datasets: `<TABLE>/<YYYY>-<MM>.parquet`."""
HOST = "waas-nas.stanford.edu"
HEATMAP_PATH = "/data/jamming/{day:%Y/%m/%d}/heatmap.json"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Encoding": "br",
}
RECHECK_DAYS = 7
FIRST_RUN_LOOKBACK = 14
MAX_PAYLOADS_PER_SAVE = 50
FIRST_DAY = date(2022, 1, 1)
"""First day of the source."""
HISTORY_PAYLOADS_PER_SAVE = MAX_FILES_PER_COMMIT - 9
"""Payloads per commit of the history run. A commit also holds the month files
of the months that the chunk before it closed, the lineage record and the
manifest. A chunk of 90 days touches at most 4 months, so a commit holds at most
4 month files, the record and the manifest: 6 files, and 3 more are kept free,
so a commit stays at or under `MAX_FILES_PER_COMMIT`."""
REPAIR_MONTHS_PER_COMMIT = 6
"""Month files per commit of the months that a killed or stopped run left with
no month file, so such a commit holds at most 7 files whatever their number."""
MAX_HISTORY_COMMITS = 25
"""Commits that add payloads in one history run, so one run makes at most this
number plus one commit for the last month files."""
LAT_RANGE = (34.0, 72.0)
LON_RANGE = (-25.0, 45.0)


def centre_in_box(lat: float, lon: float) -> bool:
    """Whether a cell centre is in the box of the data, bounds included."""
    return LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]


COLUMNS = [
    "day",
    "h3_index",
    "low_quality_count",
    "total_aircraft_count",
    "low_quality_percent",
]
MONTH_SCHEMA = pa.schema(
    [
        ("day", pa.date32()),
        ("h3_index", pa.large_string()),
        ("low_quality_count", pa.int64()),
        ("total_aircraft_count", pa.int64()),
        ("low_quality_percent", pa.float64()),
    ]
)
"""Types of a month file with no row, the same as those of a month file with rows
(pandas cannot infer them from an empty table)."""


def payload_name(day: date) -> str:
    """File name of the payload of one day.

    One name per day, so that the store compares a day fetched again with the
    same day.
    """
    return f"heatmap-{day:%Y-%m-%d}.json.br"


def decompress(body: bytes) -> bytes:
    """Decode a brotli body.

    `brotli` is imported here, not at the top, so that importing the registry
    does not load it.

    Raises:
        OSError: The body is not valid brotli.
    """
    import brotli

    try:
        decoded: bytes = brotli.decompress(body)
        return decoded
    except brotli.error as error:
        raise OSError(f"not valid brotli: {error}") from error


def make_payload(
    day: date, url: str, status: int, body: bytes, encoding: str
) -> Payload:
    """Build the payload of one day from the answer of the server.

    The body is kept in brotli as the server sent it. The store compares the
    decoded file, so the same file compressed another way is not a change.

    Args:
        day: The day of the file.
        url: The address that was fetched.
        status: The HTTP status.
        body: The body as received.
        encoding: The `Content-Encoding` header: "br", or empty for a file sent
            uncompressed, which is compressed here without loss.

    Returns:
        The payload, with the decoded file in `decoded`.

    Raises:
        OSError: The encoding is neither brotli nor empty, or the body is not valid brotli.
    """
    if encoding == "br":
        decoded = decompress(body)
    elif encoding in ("", "identity"):
        import brotli

        decoded = body
        body = brotli.compress(decoded)
    else:
        raise OSError(f"{url}: unexpected Content-Encoding {encoding!r}")
    return Payload(SOURCE, payload_name(day), body, url, status, decoded=decoded)


def fetch_days(
    days: Sequence[date],
    context: ssl.SSLContext | None = None,
    host: str = HOST,
    port: int = 443,
    skip_missing: bool = False,
) -> list[Payload]:
    """Fetch the daily heatmaps of `days` over one TLS connection.

    Args:
        days: The days to fetch.
        context: The TLS context. Default: the system roots, with the
            certificate and the host name checked.
        host: The server.
        port: The server port.
        skip_missing: Leave out a day that the server answers with 404 (not
            published yet) instead of raising.

    Returns:
        One payload per day, in the order of `days` (without the missing days
        when `skip_missing` is set).

    Raises:
        OSError: A request failed (a TLS check, a timeout, a cut answer, a body
            that is not valid brotli), or the status of a day is not 200 (a day
            not published yet gives 404, unless `skip_missing` is set). The
            message starts with the day, and `__cause__` is the first error.
    """
    started = time.monotonic()
    connection = http.client.HTTPSConnection(
        host, port, timeout=TIMEOUT, context=context or ssl.create_default_context()
    )
    payloads = []
    try:
        for day in days:
            path = HEATMAP_PATH.format(day=day)
            url = f"https://{host}{path}"
            try:
                connection.request("GET", path, headers=HEADERS)
                response = connection.getresponse()
                body = response.read()
            except (OSError, http.client.HTTPException) as error:
                raise OSError(f"{day}: {url}: {error!r}") from error
            if response.status == 404 and skip_missing:
                logger.info("stanford: %s not published yet", day)
                continue
            if response.status != 200:
                raise OSError(f"{day}: {url}: HTTP {response.status}")
            try:
                payloads.append(
                    make_payload(
                        day,
                        url,
                        response.status,
                        body,
                        response.getheader("Content-Encoding", ""),
                    )
                )
            except OSError as error:
                raise OSError(f"{day}: {url}: {error!r}") from error
    finally:
        connection.close()
    logger.info(
        "stanford: %d of %d day(s) fetched in %.1f s",
        len(payloads),
        len(days),
        time.monotonic() - started,
    )
    return payloads


Fetcher = Callable[[Sequence[date]], list[Payload]]


def day_of(name: str) -> date:
    """The day of a payload name made by `payload_name`."""
    return date.fromisoformat(name.removeprefix("heatmap-").removesuffix(".json.br"))


def stored_days(store: Store) -> list[date]:
    """The days that the raw store holds, oldest first."""
    return sorted({day_of(line["name"]) for line in store.payloads(SOURCE)})


def days_to_fetch(stored: Sequence[date], today: date) -> list[date]:
    """The days that a run requests, oldest first.

    Args:
        stored: The days in the raw store (not empty).
        today: The day of the run.

    Returns:
        Each day from the first stored day to `today` that is not stored, and
        the last `RECHECK_DAYS` stored days again.
    """
    held = set(stored)
    first = min(held)
    missing = {
        first + timedelta(days=n)
        for n in range((today - first).days + 1)
        if first + timedelta(days=n) not in held
    }
    return sorted(missing | set(sorted(held)[-RECHECK_DAYS:]))


def newest_day(today: date, fetch: Fetcher) -> list[Payload]:
    """Fetch the newest day that the source has, trying from `today` back.

    Raises:
        OSError: No day in the last `FIRST_RUN_LOOKBACK` days is published.
    """
    for back in range(FIRST_RUN_LOOKBACK):
        found = fetch([today - timedelta(days=back)])
        if found:
            return found
    raise OSError(
        f"stanford: no heatmap published in the last {FIRST_RUN_LOOKBACK} days"
    )


def catch_up(
    store: Store, today: date, fetch: Fetcher | None = None
) -> list[dict[str, Any]]:
    """Fetch the missing days and the last stored days again, and save them.

    With an empty store, only the newest published day is fetched (the days
    before it are the history, a separate task). A day that is not published
    yet (404) is left for a later run. The store adds a payload of a day only
    when the decoded file changed.

    Args:
        store: The raw store.
        today: The day of the run.
        fetch: Fetches days and leaves out the missing ones. Default:
            `fetch_days` with `skip_missing`.

    Returns:
        The manifest line of each payload fetched.
    """
    fetch = fetch or functools.partial(fetch_days, skip_missing=True)
    stored = stored_days(store)
    with downloading():
        payloads = (
            fetch(days_to_fetch(stored, today)) if stored else newest_day(today, fetch)
        )
    lines: list[dict[str, Any]] = []
    for start in range(0, len(payloads), MAX_PAYLOADS_PER_SAVE):
        lines.extend(store.save_many(payloads[start : start + MAX_PAYLOADS_PER_SAVE]))
    logger.info(
        "stanford: %d payload(s) fetched, %d new",
        len(lines),
        sum(line["stored"] for line in lines),
    )
    return lines


def month_of(day: date) -> str:
    """The calendar month of a day, as `YYYY-MM`."""
    return f"{day:%Y-%m}"


def fetched_months(lines: Sequence[Mapping[str, Any]]) -> list[str]:
    """The months of the days that a run fetched (the manifest lines of `catch_up`).

    A day whose file did not change is included: an earlier run may have saved
    the raw day and failed before it wrote the month file. `write_months`
    leaves a month whose bytes are the same.
    """
    return sorted({month_of(day_of(line["name"])) for line in lines})


def decoded_files(
    store: Store, months: Collection[str] | None = None
) -> dict[str, bytes]:
    """The newest payload of each stored day, decoded: payload name to file.

    These are the files for `context_table` and for `records.lineage`.

    Args:
        store: The raw store.
        months: Read only the days of these months (`YYYY-MM`), so that a run
            does not read each stored day. Default: every stored day.
    """
    files = {}
    for day in stored_days(store):
        if months is not None and month_of(day) not in months:
            continue
        name = payload_name(day)
        content = store.latest(SOURCE, name)
        if content is None:
            raise UserError(f"stanford: {name} is in no manifest of the store")
        files[name] = decompress(content)
    return files


class Reduction(NamedTuple):
    """Rows of the context table and the rows that the reduction left out."""

    table: pd.DataFrame
    left_out: dict[date, int]
    """Day to the number of rows of the source with no aircraft whose cell is in
    the area. A day with no such row is not a key."""


def reduce_day(day: date, decoded: bytes) -> Reduction:
    """The rows of one daily file that lie in the area, with the percentage.

    `h3` is imported here, not at the top, so that importing the registry does
    not load it.

    A row with both counts at 0 has no measure (the source lists a cell only
    when it saw an aircraft, so such a row is not data) and is left out.

    Args:
        day: The day of the file.
        decoded: The file as the source gives it: an object with the licence
            fields and the rows in its `data` list.

    Returns:
        The columns `COLUMNS`: the cells whose centre is in `LAT_RANGE` and
        `LON_RANGE` (bounds included) with at least one aircraft, with the two
        counts of the source and the percentage of aircraft with low quality,
        and the number of rows left out in the area.

    Raises:
        UserError: The file is not an object with a `data` list, or a row has
            more low quality aircraft than aircraft (a row with no aircraft and
            a low quality count included).
    """
    import h3

    document = json.load(io.BytesIO(decoded))
    if not isinstance(document, dict) or not isinstance(document.get("data"), list):
        raise UserError(f"stanford: {day} file is not an object with a data list")
    frame = pd.DataFrame(
        document["data"],
        columns=["h3Index", "lowQualityCount", "totalAircraftCount"],
    )
    bad = frame["lowQualityCount"] > frame["totalAircraftCount"]
    if bad.any():
        cell = frame["h3Index"][bad].iloc[0]
        raise UserError(
            f"stanford: {day} cell {cell}: lowQualityCount is above totalAircraftCount"
        )
    centres = [h3.cell_to_latlng(cell) for cell in frame["h3Index"]]
    inside = pd.Series(
        [centre_in_box(lat, lon) for lat, lon in centres],
        index=frame.index,
        dtype=bool,
    )
    empty = frame["totalAircraftCount"] == 0
    skipped = int((inside & empty).sum())
    kept = frame[inside & ~empty]
    table = pd.DataFrame(
        {
            "day": day,
            "h3_index": kept["h3Index"],
            "low_quality_count": kept["lowQualityCount"],
            "total_aircraft_count": kept["totalAircraftCount"],
            "low_quality_percent": kept["lowQualityCount"]
            / kept["totalAircraftCount"]
            * 100,
        },
        columns=COLUMNS,
    ).reset_index(drop=True)
    return Reduction(table, {day: skipped} if skipped else {})


def context_table(files: Mapping[str, bytes]) -> Reduction:
    """The context table: one row per cell in the area and per day.

    Args:
        files: Payload name to decoded file, as `decoded_files` returns. It is
            not empty: a month with stored days.

    Returns:
        The columns `COLUMNS`, oldest day first, and the rows left out of each
        day. A day whose rows all have no aircraft adds no row.
    """
    parts = [reduce_day(day_of(name), files[name]) for name in sorted(files)]
    left_out: dict[date, int] = {}
    for part in parts:
        left_out.update(part.left_out)
    return Reduction(
        pd.concat([part.table for part in parts], ignore_index=True), left_out
    )


class MonthCommit(NamedTuple):
    """Files to commit for the month files, and the rows left out of their days."""

    files: dict[str, bytes]
    left_out: dict[date, int]


class BuiltMonth(NamedTuple):
    """One month, read from the store and reduced."""

    path: str
    content: bytes
    files: dict[str, bytes]
    rows: int
    left_out: dict[date, int]


def build_month(store: Store, month: str) -> BuiltMonth:
    """Read the stored days of a month and reduce them to the month file.

    Args:
        store: The raw store.
        month: The month, as `YYYY-MM`.

    Raises:
        UserError: A stored day fails `reduce_day`, or a payload is not in the
            manifest of the store.
    """
    files = decoded_files(store, {month})
    table, left_out = context_table(files)
    check_in_manifest(SOURCE, files, store)
    content = io.BytesIO()
    table.to_parquet(content, index=False, schema=MONTH_SCHEMA if table.empty else None)
    return BuiltMonth(
        month_path(SOURCE, month), content.getvalue(), files, len(table), left_out
    )


def built_record(
    store: Store, built: Collection[BuiltMonth]
) -> tuple[dict[str, Any], dict[str, bytes], dict[date, int]]:
    """The lineage record, the month files and the rows left out of built months.

    It reads no stored day.

    Args:
        store: The raw store, which holds the clean store.
        built: The built months, not empty.

    Raises:
        UserError: A payload is not in the manifest of the store.
    """
    files: dict[str, bytes] = {}
    left_out: dict[date, int] = {}
    rows = 0
    for month in built:
        left_out.update(month.left_out)
        files.update(month.files)
        rows += month.rows
    record = lineage(SOURCE, files, store, rows, updated_by_source=None)
    return record, {month.path: month.content for month in built}, left_out


def commit_built(store: Store, built: Collection[BuiltMonth]) -> MonthCommit:
    """The files to commit for months that `build_month` returned.

    It reads no stored day. See `month_commit` for the rules of the result.

    Args:
        store: The raw store, which holds the clean store.
        built: The built months.

    Raises:
        UserError: A payload is not in the manifest of the store.
    """
    if not built:
        return MonthCommit({}, {})
    record, tables, left_out = built_record(store, built)
    return MonthCommit(clean_files(SOURCE, record, tables, store), left_out)


def month_commit(store: Store, months: Collection[str]) -> MonthCommit:
    """The files to commit for the month files of the context table and its lineage record.

    Each month is built from the stored days of that month only. All the months
    are reduced first: if one fails, nothing is returned, so a download that the
    mapping refuses changes neither the month files nor the record. A month file
    whose bytes do not change is left out. The record (`layout.lineage_path`) is
    in the result when a month file changed or the record alone changed, which is
    the case of an accepted download of the same files. Its `downloaded_at` is
    the time of the newest download of the days of these months, which
    `tracker quality` copies.

    The record covers these months only: its `rows` and `payloads` are those of
    these months, not of the whole table. Code that reads the record must not
    take `rows` as the size of the table.

    Args:
        store: The raw store, which holds the clean store.
        months: The months to build, as `fetched_months` returns them.

    Returns:
        Path to bytes: the changed month files and the record, empty when
        nothing changed; and the rows left out of each day of these months.

    Raises:
        UserError: A stored day fails `reduce_day`, or a payload is not in the
            manifest of the store.
    """
    return commit_built(store, [build_month(store, month) for month in sorted(months)])


def commit_months(
    store: Store, months: Collection[str]
) -> tuple[list[str], dict[date, int]]:
    """Write the changed month files and the record (`records.commit_clean`).

    The commits stay under the file limit.

    Args:
        store: The raw store, which holds the clean store.
        months: The months to build, as `fetched_months` returns them.

    Returns:
        The month file paths written, sorted, and the rows left out of each day
        of these months.

    Raises:
        UserError: A stored day fails `reduce_day`, or a payload is not in the
            manifest of the store.
    """
    return write_built(store, [build_month(store, month) for month in sorted(months)])


def write_built(
    store: Store, built: Collection[BuiltMonth]
) -> tuple[list[str], dict[date, int]]:
    """Write the changed month files and the record (`records.commit_clean`).

    The commits stay under the file limit.

    Args:
        store: The raw store, which holds the clean store.
        built: The built months.

    Returns:
        The month file paths written, sorted, and the rows left out of each day
        of these months.

    Raises:
        UserError: A payload is not in the manifest of the store.
    """
    if not built:
        return [], {}
    record, tables, left_out = built_record(store, built)
    written = commit_clean(SOURCE, record, tables, store)
    logger.info("stanford: %d month file(s) written", len(written))
    return written, left_out


def write_months(store: Store, months: Collection[str]) -> list[str]:
    """Write the month files, and list the days with rows left out in the run summary.

    Args:
        store: The raw store, which holds the clean store.
        months: The months to build, as `fetched_months` returns them.

    Returns:
        The month file paths written, sorted.

    Raises:
        UserError: A stored day fails `reduce_day`, or a payload is not in the
            manifest of the store.
    """
    written, left_out = commit_months(store, months)
    if left_out:
        write_summary(left_out_summary(left_out))
    return written


def left_out_summary(left_out: Mapping[date, int]) -> str:
    """The Markdown for the run summary: the days with rows left out, and their count."""
    return section(
        "Stanford rows with no aircraft left out",
        [
            "Rows of the source with no aircraft in the area of the table, by day:",
            "",
            *(f"- {day}: {rows}" for day, rows in sorted(left_out.items())),
        ],
    )


def commit_months_in_batches(store: Store, months: Collection[str]) -> dict[date, int]:
    """Write the month files in commits of at most `REPAIR_MONTHS_PER_COMMIT` months.

    Args:
        store: The raw store, which holds the clean store.
        months: The months to build.

    Returns:
        The rows left out of each day of these months.

    Raises:
        UserError: A stored day fails `reduce_day`, or a payload is not in the
            manifest of the store. The earlier batches stay written.
    """
    ordered = sorted(months)
    left_out: dict[date, int] = {}
    for start in range(0, len(ordered), REPAIR_MONTHS_PER_COMMIT):
        batch = ordered[start : start + REPAIR_MONTHS_PER_COMMIT]
        left_out.update(commit_months(store, batch)[1])
    return left_out


def write_accepted_months(store: Store, months: Collection[str]) -> dict[date, int]:
    """Write the month files that `reduce_day` accepts, and skip the others.

    A month that it refuses is logged with the day and the cell, and left with no
    file. It is the write of a stopped run.

    Args:
        store: The raw store, which holds the clean store.
        months: The months to build.

    Returns:
        The rows left out of each day of the months written.

    Raises:
        UserError: A payload is not in the manifest of the store. The error of
            `build_month` is logged, not raised.
    """
    left_out: dict[date, int] = {}
    batch: list[BuiltMonth] = []
    for month in sorted(months):
        try:
            batch.append(build_month(store, month))
        except UserError as error:
            logger.warning("stanford: month %s left with no file: %s", month, error)
        if len(batch) == REPAIR_MONTHS_PER_COMMIT:
            left_out.update(write_built(store, batch)[1])
            batch = []
    if batch:
        left_out.update(write_built(store, batch)[1])
    return left_out


def stored_months(store: Store) -> list[str]:
    """The months of the stored days, oldest first, as `YYYY-MM`."""
    return sorted({month_of(day) for day in stored_days(store)})


def months_without_file(store: Store) -> set[str]:
    """The months that have a stored day and no month file in the clean store."""
    return {
        month
        for month in stored_months(store)
        if store.backend.read(month_path(SOURCE, month)) is None
    }


def new_day_stored_at(store: Store) -> pd.Timestamp | None:
    """Time of the latest run that stored a day newer than all earlier days, None if none did.

    A run that stores a new file of a day already held, that fetches days again
    with no change, or that stores only days older than the newest day held
    (the history run) does not count: the source published no new day.
    """
    runs: dict[pd.Timestamp, list[date]] = {}
    seen: set[str] = set()
    for line in store.payloads(SOURCE):
        if line["name"] not in seen:
            seen.add(line["name"])
            runs.setdefault(pd.Timestamp(line["fetched_at"]), []).append(
                day_of(line["name"])
            )
    newest: date | None = None
    found: pd.Timestamp | None = None
    for fetched, days in sorted(runs.items()):
        if newest is None or max(days) > newest:
            found = fetched
            newest = max(days)
    return found


SMALL_TOTAL_MAX = 2
"""A cell has a small total when its `total_aircraft_count` is at most this."""
SMALL_SHARE_PERCENT = 1
"""A day has small totals when at least this percent of its cells have a small total."""


class DayCounts(NamedTuple):
    """The cells of one day in the month files."""

    cells: int
    """All the cells of the day."""
    small: int
    """The cells with a total of 1 or 2 aircraft."""

    @property
    def small_totals(self) -> bool:
        """Whether the day has small totals: `small` is at least 1% of `cells`."""
        return self.small * 100 >= self.cells * SMALL_SHARE_PERCENT


class RegimeChange(NamedTuple):
    """A day whose class (small totals or not) differs from the day with rows before it."""

    day: date
    previous_day: date
    """The previous day with rows, not always the previous calendar day."""
    counts: DayCounts
    previous_counts: DayCounts


def day_counts(store: Store, months: Sequence[str]) -> dict[date, DayCounts]:
    """The cells of each day with rows in the month files of `months`.

    Reads only the columns `day` and `total_aircraft_count`.

    Args:
        store: The raw store.
        months: The months to read, as `YYYY-MM`. A month with no file adds
            nothing.

    Returns:
        The counts of each day that has a row.
    """
    frames = []
    for month in months:
        content = ADAPTER.read_month(store, month)
        if content is not None:
            frames.append(
                pd.read_parquet(
                    io.BytesIO(content), columns=["day", "total_aircraft_count"]
                )
            )
    if not frames:
        return {}
    rows = pd.concat(frames, ignore_index=True)
    rows["small"] = rows["total_aircraft_count"] <= SMALL_TOTAL_MAX
    grouped = rows.groupby("day")["small"].agg(["size", "sum"])
    return {
        day: DayCounts(int(cells), int(small))
        for day, cells, small in grouped.itertuples()
    }


def changes_between(counts: Mapping[date, DayCounts]) -> list[RegimeChange]:
    """The days whose class differs from the day with rows before them.

    Args:
        counts: The counts of the days with rows.

    Returns:
        The change days, oldest first. The first day is no change day.
    """
    days = sorted(counts)
    return [
        RegimeChange(day, before, counts[day], counts[before])
        for before, day in pairwise(days)
        if counts[day].small_totals != counts[before].small_totals
    ]


def regime_changes(store: Store) -> list[RegimeChange]:
    """The change days among the `RECHECK_DAYS` newest stored days, oldest first.

    A day with no row has no class and is skipped. The day before a change day
    is the previous day with rows, also in an older month. The first day with
    rows of the table is no change day.

    Args:
        store: The raw store.

    Returns:
        The change days, empty when the store holds no day or no month file.

    Raises:
        OSError, ValueError, pyarrow.ArrowException: A month file cannot be read
            or lacks a column.
    """
    window = stored_days(store)[-RECHECK_DAYS:]
    if not window:
        return []
    first = window[0]
    months = stored_months(store)
    counts = day_counts(store, [m for m in months if m >= month_of(first)])
    older = [m for m in months if m < month_of(first)]
    while older and not any(day < first for day in counts):
        counts.update(day_counts(store, [older.pop()]))
    days = sorted(day for day in counts if day < first)[-1:]
    days += sorted(day for day in counts if day >= first)
    return changes_between({day: counts[day] for day in days})


def regime_cause(change: RegimeChange) -> str:
    """The text of the alert cause for one change day: facts and counts only."""

    def describe(day: date, counts: DayCounts) -> str:
        kind = "small totals" if counts.small_totals else "no small totals"
        return (
            f"{kind} on {day} ({counts.small} of {counts.cells} cells "
            "have a total of 1 or 2)"
        )

    return (
        f"recording of the totals changed on {change.day}: "
        f"{describe(change.previous_day, change.previous_counts)}, "
        f"then {describe(change.day, change.counts)}"
    )


def regime_causes(store: Store) -> list[str]:
    """The causes of the change days among the newest stored days.

    A month file that cannot be read, or that lacks a column, gives one cause
    and no error, so the other causes of the source stay.
    """
    try:
        return [regime_cause(change) for change in regime_changes(store)]
    except (OSError, ValueError, KeyError, pa.ArrowException) as error:
        logger.warning("the check of the recorded totals failed: %r", error)
        message = "the check of the recorded totals could not read the month files"
        return [f"{message}: {type(error).__name__}"]


@dataclass(frozen=True)
class History:
    """The result of `history`."""

    stored: int
    missing: list[date]
    seconds: float
    size: int
    left_out: dict[date, int]
    error: str | None = None


class HistoryStopped(UserError):
    """The history run stopped: `result` holds what it did before the stop."""

    def __init__(self, message: str, result: History):
        super().__init__(message)
        self.result = result


STOP_ERRORS = (
    OSError,
    http.client.HTTPException,
    UserError,
    StoreError,
)
"""The errors that stop the history run, and that its stop write also catches."""


def history(store: Store, fetch: Fetcher | None = None) -> History:
    """Fetch the days before the first stored day, back to `FIRST_DAY`, and save them.

    The days go newest first, `HISTORY_PAYLOADS_PER_SAVE` per fetch and per
    commit, so a stopped run leaves the days stored without a gap before the
    first stored day, and a rerun asks only for the days before it. A run makes
    at most `MAX_HISTORY_COMMITS` commits that add payloads, then the commits for
    the month files: a longer history needs a rerun. A day that is not
    published (404) is listed in the result and the run goes on.

    A month is complete once a chunk reaches an older month. Its month file goes
    in the commit of the next chunk, beside the payloads, so a run makes about
    one commit per chunk. The run holds the decoded days of the months of one
    commit at a time. The months still open at the end of the run, or when it
    stops, are written last, in commits of at most `REPAIR_MONTHS_PER_COMMIT`
    months, so a stop keeps the month files of its stored days. If an earlier run was killed between two commits, the months
    that have stored days and no month file are written first, in commits of at
    most `REPAIR_MONTHS_PER_COMMIT` months (the month that the first chunk
    continues is written when it closes).

    When the run stops, for any error, it writes the month files of the months
    that have stored days and that `reduce_day` accepts (a month that it refuses
    has no file), then raises `HistoryStopped`, which holds the result so far.
    If that write fails too, the first error is the one reported.

    Args:
        store: The raw store. It must hold a day (the daily ingest ran).
        fetch: Fetches days and leaves out the missing ones. Default:
            `fetch_days` with `skip_missing`.

    Returns:
        The days stored, the days that are not published, the time of the run
        and the bytes added to the raw store.

    Raises:
        UserError: The store holds no day.
        HistoryStopped: A fetch failed (a TLS error, a timeout, a bad status, a
            cut answer: the message has the day and the error), a stored day
            that `reduce_day` refuses (the message has the day and the cell), or
            the raw store gave an error. It is a `UserError`.
        StoreError: The first read of the raw store failed.
        OSError: The first read of the raw store failed at the backend.
    """
    fetch = fetch or functools.partial(fetch_days, skip_missing=True)
    stored = stored_days(store)
    if not stored:
        raise UserError("stanford: the store holds no day, run `tracker ingest` first")
    started = time.monotonic()
    wanted = [
        stored[0] - timedelta(days=n)
        for n in range(1, (stored[0] - FIRST_DAY).days + 1)
    ]
    limit = MAX_HISTORY_COMMITS * HISTORY_PAYLOADS_PER_SAVE
    if len(wanted) > limit:
        logger.info("stanford: %d day(s) left for a rerun", len(wanted) - limit)
        wanted = wanted[:limit]
    stored_count = 0
    missing: list[date] = []
    size = 0
    left_out: dict[date, int] = {}
    pending = months_without_file(store)
    try:
        repair = pending - {month_of(wanted[0])} if wanted else set()
        left_out.update(commit_months_in_batches(store, repair))
        pending -= repair
        for start in range(0, len(wanted), HISTORY_PAYLOADS_PER_SAVE):
            chunk = wanted[start : start + HISTORY_PAYLOADS_PER_SAVE]
            payloads = fetch(chunk)
            got = {day_of(payload.name) for payload in payloads}
            missing.extend(day for day in chunk if day not in got)
            closed = pending - {month_of(chunk[0])} if payloads else set()
            extra = month_commit(store, closed)
            left_out.update(extra.left_out)
            saved = store.save_many(payloads, extra.files) if payloads else []
            stored_count += len(saved)
            pending -= closed
            pending.update(fetched_months(saved))
            size += sum(
                len(payload.content)
                for payload, line in zip(payloads, saved, strict=True)
                if line["stored"]
            )
        left_out.update(commit_months_in_batches(store, pending))
    except STOP_ERRORS as error:
        try:
            left_out.update(write_accepted_months(store, pending))
        except STOP_ERRORS as second:
            logger.warning("stanford: the month files were not written: %s", second)
        stopped = History(
            stored_count,
            sorted(missing),
            time.monotonic() - started,
            size,
            left_out,
            str(error),
        )
        raise HistoryStopped(f"stanford history stopped: {error}", stopped) from error
    return History(
        stored_count, sorted(missing), time.monotonic() - started, size, left_out
    )


def history_summary(result: History) -> str:
    """The Markdown for the run summary: days stored, missing days, time, size.

    A stopped run adds its error. It ends with the days that have rows left out,
    when there are some.
    """
    gaps = ", ".join(f"{day}" for day in result.missing) or "none"
    lines = [
        f"- Days stored: {result.stored}",
        f"- Missing days (404): {len(result.missing)} ({gaps})",
        f"- Time: {result.seconds:.0f} s",
        f"- Added to the raw store: {result.size / 1e6:.1f} MB",
    ]
    if result.error:
        lines.append(f"- Error: {result.error}")
    summary = section("Stanford history", lines)
    if result.left_out:
        summary += "\n" + left_out_summary(result.left_out)
    return summary


def ingest_days(store: Store) -> None:
    """The ingest of this source: catch up the days, then write the month files.

    Nothing is written to the clean store when the fetch fails, so the table
    keeps its last data.
    """
    lines = catch_up(store, clock.utc_now().date())
    write_months(store, fetched_months(lines))


def rebuild_months(store: Store) -> bool:
    """Write the month files of every stored day again, offline.

    A rebuild of more month files than one commit holds makes several commits.
    If it stops between two, run it again: the daily ingest writes only the
    months of the days that it fetched.

    Returns:
        False when the raw store holds no day, true otherwise.
    """
    months = stored_months(store)
    if months:
        write_months(store, months)
    return bool(months)


def has_table(store: Store) -> bool:
    """Whether the clean store holds a month file of the table."""
    return ADAPTER.table_days(store) is not None


class Stanford(ContextSource):
    """The daily heatmaps of the Stanford GPS Lab, reduced to a context table."""

    key = SOURCE
    table = TABLE
    columns = COLUMNS
    holds = translatable(
        "daily measures of interference with satellite navigation (GNSS)"
    )

    @override
    def ingest(self, store: Store) -> None:
        """Catch up the days, then write the month files (see `ingest_days`)."""
        ingest_days(store)

    @override
    def rebuild(self, store: Store) -> bool:
        """Write the month files again from the stored days (see `rebuild_months`)."""
        return rebuild_months(store)

    @override
    def has_table(self, store: Store) -> bool:
        """Whether the clean store holds a month file (see the function `has_table`)."""
        return has_table(store)

    @override
    def stored_months(self, store: Store) -> list[str]:
        """The months of the stored days (see the function `stored_months`)."""
        return stored_months(store)

    @override
    def stored_days(self, store: Store) -> list[date]:
        """The days that the raw store holds (see the function `stored_days`)."""
        return stored_days(store)

    @override
    def new_day_stored_at(self, store: Store) -> pd.Timestamp | None:
        """Time of the latest run that stored a new day (see the function)."""
        return new_day_stored_at(store)

    @override
    def extra_causes(self, store: Store) -> list[str]:
        """A change of the recorded totals (see the function `regime_causes`)."""
        return regime_causes(store)


ADAPTER = Stanford()
