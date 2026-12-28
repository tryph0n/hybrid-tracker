"""Quality table and run summary: one row per source and per run.

Run through the `tracker` command: `uv run tracker quality [--out build]`, after
`tracker build`. A raw store is needed (see `tracker.store`).

The master copy of the table is `quality/quality.parquet` in the raw store. Each
run appends its rows, so the table keeps the trend. The raw store also keeps
`quality/event_ids.parquet`, the event ids of the previous run, which the next
run compares with to count rows added and removed. The counts read the clean
tables, so a refresh that the shrink guard rejected leaves the clean table
unchanged and counts as no change. The table is also written to
`<out>/<family>/quality.parquet` for each family, with the rows of the sources
of that family. The run summary is Markdown, appended to the file named by
`GITHUB_STEP_SUMMARY` when it is set, and logged otherwise.

A problem of one source does not fail the run. Each source has a list of causes:
no clean table (the source is left out of the build and gets a row of zeros),
a refresh that failed (the record of `tracker.records`), no row in its clean
table, or, for a live source, no successful fetch for more than
`MAX_FETCH_AGE_DAYS` days. For a live source, a failed refresh is a cause only
when it failed after a successful download: a failed download alone is no cause,
the three-day rule covers it. The cause of an earlier failure after a download
stays through later failed downloads, until a refresh succeeds. For a static
source, which is refreshed by hand, any failed refresh is a cause and the
three-day rule does not apply. The causes are in the `cause` column of the row
and in the run summary. `alerts.json` in the build folder is an object that maps
each source that has a cause, or a failed download of a live source, to
`{"causes": [{"cause": text, "at": time or null}], "download_error": text or
null}`: `at` is the time of the run where a refresh failed after a download,
when a later failed download is the last error. The alert issues show the
failed download apart from the causes. The object is empty when no source has
either. The run fails only when no source has a clean table.

A context source (`Source.table`) has no events: its row counts the rows of its
month files, gives the newest stored day as `latest_event_date`, and leaves the
columns of events empty. A stored day can have no row in the table: the table
leaves out the rows of the source with no aircraft, so a day whose rows all have
none counts as the newest day but adds no row. Its `downloaded_at` comes from
the record that `stanford.write_months` writes once it reduced the fetched
months, blank when there is none. It has a cause when no run stored a new day
for more than the days that its adapter gives in
`ContextSource.max_new_day_age_days` (7 by default, 14 for EUvsDisinfo, which
publishes once a week), since the days fetched again keep `last_fetch_at`
recent. A context source can also give causes of its own check
(`ContextSource.extra_causes`). Stanford gives one for each change day among its
7 newest stored days: a day where the cells with a total of 1 or 2
change from under 1% of its cells to at least 1%, or back, compared with the
previous day with rows. The cause names the day and the counts of both days. It
stays while the change day is among the 7 newest stored days (the days that
each run fetches again), so the alert closes by itself about a week later when
the source publishes each day. A fault of an extra check gives one cause, `the
source's own check failed`, and the other causes stay. A month file that cannot
be read still stops the run, as before.
"""

import io
import logging
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from tracker import clock
from tracker.errors import UserError
from tracker.layout import (
    ALERTS_NAME,
    EVENT_IDS_PATH,
    QUALITY_FILE,
    QUALITY_PATH,
    clean_path,
)
from tracker.method import MAX_FETCH_AGE_DAYS
from tracker.records import encode_record, read_failure, read_lineage
from tracker.schema import (
    QUALITY_DOWNLOADED_AT,
    QUALITY_LAST_FETCH_AT,
    QUALITY_LATEST_EVENT_DATE,
    QUALITY_ROWS,
    QUALITY_ROWS_ADDED,
    QUALITY_ROWS_REMOVED,
    QUALITY_RUN_AT,
    QUALITY_SOURCE,
    QUALITY_UPDATED_BY_SOURCE,
    REQUIRED,
)
from tracker.sources import FAMILIES, SOURCES, family_sources
from tracker.sources.base import ContextSource
from tracker.store import Store
from tracker.summary import section, write_summary

logger = logging.getLogger(__name__)

REFRESH_FAILED = "refresh failed: "


KEY_COLUMNS = [*REQUIRED, "lat", "lon", "actors"]
"""Columns whose share of empty values is counted. `lat` and `lon` are here
because an event with no coordinates is not on the map. `actors` counts only
the rows whose attribution is not `none`."""

COUNT_COLUMNS = [
    QUALITY_ROWS,
    QUALITY_ROWS_ADDED,
    QUALITY_ROWS_REMOVED,
    "none_events",  # events with the attribution "none"
    "none_added",  # events with the attribution "none" that the previous run did not have
]
EMPTY_COLUMNS = [
    f"empty_{column}"  # share of empty cells (0 to 1) in one column of the source: each required column of events, lat, lon and actors (among the events with an actor link); empty for a context table
    for column in KEY_COLUMNS
]
TEXT_COLUMNS = [
    QUALITY_RUN_AT,
    QUALITY_SOURCE,
    QUALITY_LATEST_EVENT_DATE,
    QUALITY_LAST_FETCH_AT,
    QUALITY_DOWNLOADED_AT,
    QUALITY_UPDATED_BY_SOURCE,
    "cause",
]
COLUMNS = [
    QUALITY_RUN_AT,
    QUALITY_SOURCE,
    *COUNT_COLUMNS,
    *EMPTY_COLUMNS,
    QUALITY_LATEST_EVENT_DATE,
    QUALITY_LAST_FETCH_AT,
    QUALITY_DOWNLOADED_AT,
    QUALITY_UPDATED_BY_SOURCE,
    "cause",  # why the source has an alert, empty when it has none
]


def read_table(store: Store, path: str) -> pd.DataFrame | None:
    """A Parquet file of the raw store, or None when it does not exist."""
    content = store.backend.read(path)
    return None if content is None else pd.read_parquet(io.BytesIO(content))


def to_parquet(frame: pd.DataFrame) -> bytes:
    """The bytes of a frame as a Parquet file."""
    buffer = io.BytesIO()
    frame.to_parquet(buffer, index=False)
    return buffer.getvalue()


def empty_share(values: pd.Series, rows: pd.Series | None = None) -> float | None:
    """Share of missing or empty cells in `values`, None when there is no row.

    Args:
        values: The cells.
        rows: Which cells count, as a boolean series. All of them when omitted.
    """
    if rows is not None:
        values = values[rows]
    if values.empty:
        return None
    return float((values.isna() | values.eq("")).mean())


def last_fetch(store: Store, name: str) -> pd.Timestamp | None:
    """Time of the latest successful fetch of a source, from its manifest.

    A line with an HTTP status of 200 to 299 counts, also when the payload was
    identical and not saved again.
    """
    times = [
        pd.Timestamp(line["fetched_at"])
        for line in store.manifest(name)
        if 200 <= line["status"] < 300
    ]
    return max(times) if times else None


def shared_fields(
    name: str,
    fetched: pd.Timestamp | None,
    run_at: str,
    lineage: Mapping[str, Any] | None,
    causes: Sequence[str],
) -> dict[str, object]:
    """The fields that `source_row` and `context_row` give the same meaning.

    Args:
        name: Key of `SOURCES`.
        fetched: Time of its last successful fetch.
        run_at: Time of this run, ISO format.
        lineage: The lineage record of its clean table or month files, None
            when it has none. It gives `downloaded_at`, blank otherwise.
        causes: Why the source has an alert, joined in the `cause` column.

    Returns:
        `run_at`, `source`, `last_fetch_at`, `downloaded_at` and `cause`.
    """
    return {
        QUALITY_RUN_AT: run_at,
        QUALITY_SOURCE: name,
        QUALITY_LAST_FETCH_AT: None if fetched is None else fetched.isoformat(),
        QUALITY_DOWNLOADED_AT: (lineage or {}).get("downloaded_at"),
        "cause": "; ".join(causes) or None,
    }


def source_row(
    name: str,
    events: pd.DataFrame,
    previous_ids: set[str] | None,
    fetched: pd.Timestamp | None,
    run_at: str,
    lineage: Mapping[str, Any] | None = None,
    causes: Sequence[str] = (),
) -> dict[str, object]:
    """The quality row of one source for this run.

    Args:
        name: Key of `SOURCES`.
        events: Its clean table.
        previous_ids: Event ids of the previous run, None for a first run.
        fetched: Time of its last successful fetch.
        run_at: Time of this run, ISO format.
        lineage: The lineage record of its clean table, None when it has none.
            It gives `downloaded_at` and `updated_by_source`, blank otherwise.
        causes: Why the source has an alert, joined in the `cause` column.
    """
    lineage = lineage or {}
    ids = set(events["event_id"])
    is_none = events["attribution"] == "none"
    new = ids if previous_ids is None else ids - previous_ids
    removed = set() if previous_ids is None else previous_ids - ids
    row: dict[str, object] = {
        **shared_fields(name, fetched, run_at, lineage, causes),
        QUALITY_ROWS: len(events),
        QUALITY_ROWS_ADDED: len(new),
        QUALITY_ROWS_REMOVED: len(removed),
        "none_events": int(is_none.sum()),
        "none_added": int((is_none & events["event_id"].isin(new)).sum()),
    }
    for column in KEY_COLUMNS:
        counted = ~is_none if column == "actors" else None
        row[f"empty_{column}"] = empty_share(events[column], counted)
    row[QUALITY_LATEST_EVENT_DATE] = None if events.empty else str(events["date"].max())
    row[QUALITY_UPDATED_BY_SOURCE] = lineage.get("updated_by_source")
    return row


def context_row(
    name: str,
    days: pd.DataFrame,
    fetched: pd.Timestamp | None,
    run_at: str,
    lineage: Mapping[str, Any] | None = None,
    causes: Sequence[str] = (),
    latest_day: date | None = None,
) -> dict[str, object]:
    """The quality row of one context source for this run.

    Args:
        name: Key of `SOURCES`.
        days: A frame with the `day` column of its month files.
        fetched: Time of its last successful fetch.
        run_at: Time of this run, ISO format.
        lineage: The record of its month files, None when it has none. It gives
            `downloaded_at`, blank otherwise.
        causes: Why the source has an alert, joined in the `cause` column.
        latest_day: The newest stored day, which can have no row in `days`.
    """
    row: dict[str, object] = {
        **shared_fields(name, fetched, run_at, lineage, causes),
        QUALITY_ROWS: len(days),
        QUALITY_ROWS_ADDED: 0,
        QUALITY_ROWS_REMOVED: 0,
        "none_events": 0,
        "none_added": 0,
    }
    row.update({f"empty_{column}": None for column in KEY_COLUMNS})
    row[QUALITY_LATEST_EVENT_DATE] = None if latest_day is None else str(latest_day)
    row[QUALITY_UPDATED_BY_SOURCE] = None
    return row


def typed(table: pd.DataFrame) -> pd.DataFrame:
    """The table with the column order and types of `COLUMNS`.

    A column that the table lacks, as in the rows of the runs before it existed,
    is added with blank values.
    """
    table = table.reindex(columns=COLUMNS).copy()
    for column in COUNT_COLUMNS:
        table[column] = table[column].astype("int64")
    for column in EMPTY_COLUMNS:
        table[column] = table[column].astype("float64")
    for column in TEXT_COLUMNS:
        table[column] = (
            table[column].astype("object").where(table[column].notna(), None)
        )
    return table


def causes(
    name: str,
    events: pd.DataFrame | None,
    fetched: pd.Timestamp | None,
    failure: Mapping[str, Any] | None,
    now: pd.Timestamp,
    new_day: pd.Timestamp | None = None,
    extra: Sequence[str] = (),
) -> list[str]:
    """Why a source has an alert in this run, empty when it has none.

    Args:
        name: Key of `SOURCES`.
        events: Its clean table, None when it has none. For a context source,
            a frame with its `day` column.
        fetched: Time of its last successful fetch.
        failure: The record of its last refresh error, None when it succeeded. A
            live source takes the last failure after a download, a static
            source the last error of any step.
        now: Time of this run.
        new_day: For a context source, time of the latest run that stored a new
            day. A successful fetch does not move it.
        extra: For a context source, the causes that its adapter checks itself
            (`ContextSource.extra_causes`).
    """
    found = []
    if events is None:
        found.append("no clean table")
    elif events.empty:
        found.append("no row in the clean table")
    if failure is not None:
        refresh = (
            failure["refresh_error"]
            if SOURCES[name].kind == "live"
            else failure["error"]
        )
        if refresh is not None:
            found.append(f"{REFRESH_FAILED}{refresh}")
    if SOURCES[name].kind == "live":
        if fetched is None:
            found.append("no successful fetch")
        elif now - fetched > timedelta(days=MAX_FETCH_AGE_DAYS):
            found.append(
                f"no successful fetch since {fetched.isoformat()} "
                f"(more than {MAX_FETCH_AGE_DAYS} days)"
            )
    adapter = SOURCES[name].adapter
    if (
        isinstance(adapter, ContextSource)
        and new_day is not None
        and now - new_day > timedelta(days=adapter.max_new_day_age_days)
    ):
        found.append(
            f"no new day stored since {new_day.isoformat()} "
            f"(more than {adapter.max_new_day_age_days} days)"
        )
    return [*found, *extra]


def download_error(name: str, failure: Mapping[str, Any] | None) -> str | None:
    """The error of the last refresh when a live source failed its download.

    It is no cause by itself: the three-day rule covers a failed download.
    """
    if failure is None or SOURCES[name].kind != "live" or not failure["download"]:
        return None
    return str(failure["error"])


def alert_entry(
    name: str, found: Sequence[str], failure: Mapping[str, Any] | None
) -> dict[str, Any]:
    """The `alerts.json` entry of a source: its causes and its failed download.

    A cause of a refresh that failed after a download gets the time of that run
    when a failed download is the last error: the mapping did not run again.
    """
    failed = download_error(name, failure)
    at = None if failure is None or failed is None else failure["refresh_failed_at"]
    return {
        "causes": [
            {"cause": cause, "at": at if cause.startswith(REFRESH_FAILED) else None}
            for cause in found
        ],
        "download_error": failed,
    }


def alerts_summary(alerts: Mapping[str, Sequence[str]]) -> str:
    """The run summary section that names each source with a cause."""
    return section(
        "Sources with an alert",
        [f"- `{name}`: {cause}" for name, found in alerts.items() for cause in found],
    )


def cell(value: Any) -> str:
    """A table cell as text: a share as a percentage, a missing value as empty."""
    if value is None or pd.isna(value):
        return ""
    if isinstance(value, float):
        return f"{value:.1%}"
    return str(value)


def render(table: pd.DataFrame) -> str:
    """The rows of one run as a Markdown table, with the count of `none` events."""
    header = "| " + " | ".join(COLUMNS) + " |"
    divider = "|" + "---|" * len(COLUMNS)
    lines = [
        "## Data quality",
        "",
        header,
        divider,
        *(
            "| " + " | ".join(cell(row[column]) for column in COLUMNS) + " |"
            for _, row in table.iterrows()
        ),
        "",
        (
            f"Events with attribution none: {int(table['none_events'].sum())} "
            f"({int(table['none_added'].sum())} new in this run)."
        ),
        "",
    ]
    return "\n".join(lines)


def read_tables(store: Store) -> dict[str, pd.DataFrame | None]:
    """The stored table of each source: its clean table, or its days.

    Args:
        store: The raw store.

    Returns:
        The table of each key of `SOURCES`, None when it has no clean table.

    Raises:
        UserError: No source has a clean table.
    """
    tables = {
        name: source.adapter.table_days(store)
        if isinstance(source.adapter, ContextSource)
        else read_table(store, clean_path(name))
        for name, source in SOURCES.items()
    }
    if all(events is None for events in tables.values()):
        raise UserError("no source has a clean table, run `tracker ingest`")
    return tables


def own_causes(name: str, adapter: object, store: Store) -> list[str]:
    """The causes that a context source checks itself, none for another source.

    A fault of the check gives one cause, with the error in the log.

    Args:
        name: Key of `SOURCES`.
        adapter: The adapter of the source.
        store: The raw store.
    """
    if not isinstance(adapter, ContextSource):
        return []
    try:
        return adapter.extra_causes(store)
    except Exception as error:
        # An extra check is a bonus: a fault in it must not stop the daily run
        # or hide the other causes of the source.
        logger.exception("the own check of %s failed", name)
        return [f"the source's own check failed: {type(error).__name__}"]


def source_rows(
    store: Store,
    tables: Mapping[str, pd.DataFrame | None],
    history: pd.DataFrame | None,
    stored_ids: pd.DataFrame | None,
    now: pd.Timestamp,
) -> tuple[
    list[dict[str, object]],
    pd.DataFrame,
    dict[str, list[str]],
    dict[str, dict[str, Any]],
]:
    """The quality row, the alerts and the event ids of each source.

    Args:
        store: The raw store.
        tables: The result of `read_tables`.
        history: The stored quality table, None for a first run.
        stored_ids: The stored event ids of the previous run, None if none.
        now: Time of this run.

    Returns:
        The rows, the event ids of the event sources, the causes of each source
        that has one, and the alert entry of each source that has one.
    """
    run_at = now.isoformat()
    seen = set() if history is None else set(history[QUALITY_SOURCE])
    rows = []
    all_ids = []
    alerts = {}
    entries = {}
    for name, events in tables.items():
        fetched = last_fetch(store, name)
        adapter = SOURCES[name].adapter
        new_day = (
            adapter.new_day_stored_at(store)
            if isinstance(adapter, ContextSource)
            else None
        )
        failure = read_failure(name, store)
        extra = own_causes(name, adapter, store)
        found = causes(name, events, fetched, failure, now, new_day, extra)
        if found:
            alerts[name] = found
        if found or download_error(name, failure):
            entries[name] = alert_entry(name, found, failure)
        if isinstance(adapter, ContextSource):
            days = pd.DataFrame({"day": []}) if events is None else events
            rows.append(
                context_row(
                    name,
                    days,
                    fetched,
                    run_at,
                    read_lineage(name, store),
                    found,
                    max(adapter.stored_days(store), default=None),
                )
            )
            continue
        if events is None:
            events = pd.DataFrame(
                {column: [] for column in ["event_id", "date", *KEY_COLUMNS]}
            )
        previous = None
        if name in seen and stored_ids is not None:
            previous = set(stored_ids.loc[stored_ids["source"] == name, "event_id"])
        rows.append(
            source_row(
                name,
                events,
                previous,
                fetched,
                run_at,
                read_lineage(name, store),
                found,
            )
        )
        all_ids.append(pd.DataFrame({"source": name, "event_id": events["event_id"]}))
    ids = pd.concat(all_ids, ignore_index=True)
    return rows, ids, alerts, entries


def write_all(
    store: Store,
    out: Path,
    table: pd.DataFrame,
    current: pd.DataFrame,
    ids: pd.DataFrame,
    alerts: Mapping[str, Sequence[str]],
    entries: Mapping[str, Any],
    run_at: str,
) -> None:
    """Write the local files, then commit to the store, then write the summary.

    The raw store is the master copy, so it gets the rows of a run only when
    the run wrote all its local files. When a local write fails, the store is
    unchanged. When the commit fails, the local files hold rows that the store
    lacks, and the run summary is not written; the command fails, so the data
    job stops before the publish job.

    Args:
        store: The raw store, which gets the quality table and the event ids.
        out: The folder of `tracker build`.
        table: The history with the rows of this run.
        current: The rows of this run.
        ids: The event ids of this run.
        alerts: The causes of each source that has one.
        entries: The alert entry of each source that has one.
        run_at: Time of this run, ISO format.
    """
    for family in FAMILIES:
        folder = out / family
        folder.mkdir(parents=True, exist_ok=True)
        in_family = table[QUALITY_SOURCE].isin(family_sources(family))
        (folder / QUALITY_FILE).write_bytes(to_parquet(table[in_family]))
    (out / ALERTS_NAME).write_bytes(encode_record(entries))
    store.backend.commit(
        {QUALITY_PATH: to_parquet(table), EVENT_IDS_PATH: to_parquet(ids)},
        f"quality: run at {run_at}",
    )
    write_summary(render(current) + (alerts_summary(alerts) if alerts else ""))


def run(store: Store, out: Path) -> pd.DataFrame:
    """Compute the rows of this run and write them everywhere.

    A source with no clean table gets a row with no events and the cause
    `no clean table`. Every cause of one source goes to the `cause` column and
    to `<out>/alerts.json`, and so does the failed download of a live source
    that is no cause; none of them fails the run. No check runs after the
    writes. The order is: the local files, the commit to the raw
    store, the run summary.

    Args:
        store: The raw store: clean tables, manifests, failure records, and the
            master copy of the quality table.
        out: The folder of `tracker build`. Each family folder gets
            `quality.parquet`, created if needed, and the folder gets
            `alerts.json`.

    Returns:
        The rows of this run.

    Raises:
        UserError: No source has a clean table. Nothing is written.
    """
    now = clock.utc_now()
    run_at = now.isoformat()
    history = read_table(store, QUALITY_PATH)
    stored_ids = read_table(store, EVENT_IDS_PATH)
    tables = read_tables(store)
    rows, ids, alerts, entries = source_rows(store, tables, history, stored_ids, now)
    current = typed(pd.DataFrame(rows))
    table = current if history is None else pd.concat([typed(history), current])
    table = table.reset_index(drop=True)
    write_all(store, out, table, current, ids, alerts, entries, run_at)
    return current
