"""Read the published tables from the public Hugging Face dataset.

The dashboard reads `events.parquet` of the NonCommercial dataset, which holds
the rows of both licence families, and its `quality.parquet` for the dates of
each source (blank when that file cannot be read), and its
`threat_actors.parquet` for the aliases and the countries of the groups (none
when that file cannot be read), and its `gnss_layer.parquet` for the GNSS
interference layer, with the id of each cell in place of its H3 index (none when
that file cannot be read). For a context source
(`Source.table`), it reads the first and the newest day from the Parquet
statistics of the oldest and the newest month file, not the rows (blank when
those files cannot be read). When the Hub cannot be read, it gives the data of
the last good read of the same revision when the caller passes one
(`load_published`), else it reads a snapshot of the same file that the image
build bundles in a folder, with the revision and the date of that snapshot in
`snapshot.json`; the snapshot has no month file, so the days of each context
source are blank.

This module has no Streamlit code: the app adds the cache.
"""

import datetime
import json
import logging
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from tracker import gnss_cells
from tracker.errors import UserError
from tracker.layout import (
    ACTORS_FILE,
    EVENTS_FILE,
    GNSS_LAYER_FILE,
    MONTH_FILE_PATTERN,
    QUALITY_FILE,
)
from tracker.paths import SNAPSHOT_DIR
from tracker.sources import CONTEXT_TABLES, DATASETS
from tracker.store import hub_gave_no_answer

logger = logging.getLogger(__name__)

FAMILY = "nc"
"""Licence family of the dataset that the dashboard reads."""

REPO_ID = DATASETS[FAMILY]
"""Dataset that the dashboard reads."""

SNAPSHOT_INFO = "snapshot.json"
DEFAULT_REVISION = "main"
REVISION_VARIABLE = "HYBRID_TRACKER_REVISION"
SNAPSHOT_VARIABLE = "HYBRID_TRACKER_SNAPSHOT_DIR"

UNREACHABLE = "unreachable"
UNREADABLE = "unreadable"


@dataclass(frozen=True)
class Published:
    """The published events and the revision they come from."""

    events: pd.DataFrame
    """The rows, with the columns of `tracker.schema.PUBLISHED_COLUMNS`."""

    revision: str
    """Commit hash (40 characters) of the revision read, or "unknown" for a
    snapshot with no `snapshot.json`."""

    date: str
    """Date of that commit, `YYYY-MM-DD` (UTC), or an empty text when unknown."""

    from_snapshot: bool
    """True when the Hub could not be read and the bundled snapshot was used.
    False for a good read and for the data of the last good read that a failed
    read left in place (see `load_published`)."""

    failure: str = ""
    """Why the Hub was not used: `UNREACHABLE` when it gave no answer,
    `UNREADABLE` when it answered but the data could not be read at the revision
    (unknown revision, unreadable file). Empty after a good read. With
    `from_snapshot` True it says why the snapshot is used; with `from_snapshot`
    False it says why the data of the last good read is kept."""

    quality: pd.DataFrame | None = None
    """The quality table at the same revision, or None when it cannot be read
    (the snapshot, a revision before the table had the date columns)."""

    actors: pd.DataFrame | None = None
    """The table of the threat groups (`threat_actors.parquet`) at the same
    revision, or None when it cannot be read (the snapshot, a revision before
    2.11.0)."""

    layer: pd.DataFrame | None = None
    """The GNSS interference layer at the same revision (`gnss_layer.parquet`),
    with `cell_id` (the id of the cell in the shapes file of the small cells, see
    `tracker.gnss_cells`) in place of `h3_index`, in the smallest integer types.
    None when it cannot be read (the snapshot, a revision before 2.13.0)."""

    context: dict[str, tuple[datetime.date, datetime.date] | None] = field(
        default_factory=dict
    )
    """The first and the newest day of each context source that has month files
    at the same revision. None when its files cannot be read (a read error, or
    the snapshot, which has no month file). A source with no month file at the
    revision has no entry."""


def configured_revision() -> str:
    """Revision to read: the `HYBRID_TRACKER_REVISION` variable, else `main`."""
    return os.environ.get(REVISION_VARIABLE) or DEFAULT_REVISION


def snapshot_dir() -> Path:
    """Folder of the bundled snapshot.

    This is the `HYBRID_TRACKER_SNAPSHOT_DIR` variable, else `data/snapshot`.
    """
    configured = os.environ.get(SNAPSHOT_VARIABLE)
    return Path(configured) if configured else SNAPSHOT_DIR


def fetch(revision: str) -> tuple[Path, str, str]:
    """Download `events.parquet` at a revision and read the date of that commit.

    The revision is resolved to a commit hash first. The file is then fetched at
    that hash, so the Hugging Face disk cache serves it again with no download.

    Args:
        revision: A branch, a tag or a commit hash.

    Returns:
        The path of the local file, the commit hash and the commit date.

    Raises:
        Exception: Any error of the Hub client when the Hub cannot be reached or
            the revision does not exist.
    """
    from huggingface_hub import HfApi, hf_hub_download

    commits = HfApi().list_repo_commits(REPO_ID, repo_type="dataset", revision=revision)
    commit = commits[0]
    path = hf_hub_download(
        REPO_ID, EVENTS_FILE, repo_type="dataset", revision=commit.commit_id
    )
    return Path(path), commit.commit_id, commit.created_at.date().isoformat()


def fetch_table(
    file: str, commit: str, columns: list[str] | None = None
) -> pd.DataFrame:
    """Download a small Parquet table of the dataset at a commit hash and read it.

    Args:
        file: The name of the file.
        commit: A commit hash.
        columns: The columns to read, or None for all of them.
    """
    from huggingface_hub import hf_hub_download

    path = hf_hub_download(REPO_ID, file, repo_type="dataset", revision=commit)
    return pd.read_parquet(path, columns=columns)


def fetch_quality(commit: str) -> pd.DataFrame:
    """Download `quality.parquet` at a commit hash and read it."""
    return fetch_table(QUALITY_FILE, commit)


def fetch_actors(commit: str) -> pd.DataFrame:
    """Download `threat_actors.parquet` at a commit hash and read it."""
    return fetch_table(ACTORS_FILE, commit)


LAYER_COLUMNS = [
    "period",
    "first_day",
    "last_day",
    "h3_index",
    "low_quality_count",
    "total_aircraft_count",
    "days_with_data",
]
"""The columns of `gnss_layer.parquet` that the display reads: the share is
computed from the two counts, so `low_quality_percent` stays unread."""


def layer_ids(layer: pd.DataFrame, ids: Mapping[str, int]) -> pd.DataFrame:
    """The layer with the id of each cell in place of its H3 index.

    The integer columns take the smallest integer type that holds them, so the
    table stays small in memory. A row whose cell is not in `ids` is dropped and
    logged: the data run refuses such a file, so only a file made for another
    shapes file has one.

    Args:
        layer: The table of `gnss_layer.parquet`.
        ids: The id of each H3 index of the shapes file.
    """
    cell_id = layer["h3_index"].map(ids)
    unknown = cell_id.isna()
    if unknown.any():
        logger.warning(
            "%s has %d rows whose cell is not in the shapes file, dropped",
            GNSS_LAYER_FILE,
            int(unknown.sum()),
        )
    layer = layer.assign(cell_id=cell_id.astype("float64")).loc[~unknown]
    layer = layer.drop(columns="h3_index").astype({"cell_id": "int64"})
    for column in layer.columns[layer.dtypes.map(pd.api.types.is_integer_dtype)]:
        layer[column] = pd.to_numeric(layer[column], downcast="integer")
    return layer.reset_index(drop=True)


def fetch_layer(commit: str) -> pd.DataFrame:
    """Download `gnss_layer.parquet` at a commit hash and read it with cell ids."""
    table = fetch_table(GNSS_LAYER_FILE, commit, LAYER_COLUMNS)
    return layer_ids(table, gnss_cells.cell_ids())


def read_optional(
    fetcher: Callable[[str], pd.DataFrame], file: str, commit: str, effect: str
) -> pd.DataFrame | None:
    """A table at a commit, or None when it cannot be read.

    The table is optional for the dashboard, so any error is logged as a warning.

    Args:
        fetcher: The function that downloads the table.
        file: The name of the file, for the log.
        commit: A commit hash.
        effect: What stays empty without the table, for the log.
    """
    try:
        return fetcher(commit)
    except Exception:
        logger.warning(
            "Could not read %s at %s, %s", file, commit, effect, exc_info=True
        )
        return None


def read_quality(commit: str) -> pd.DataFrame | None:
    """The quality table at a commit, or None when it cannot be read."""
    return read_optional(
        fetch_quality, QUALITY_FILE, commit, "the dates of the sources stay empty"
    )


def read_actors(commit: str) -> pd.DataFrame | None:
    """The table of the threat groups at a commit, or None when it cannot be read."""
    return read_optional(
        fetch_actors,
        ACTORS_FILE,
        commit,
        "the groups show without aliases and countries",
    )


def read_layer(commit: str) -> pd.DataFrame | None:
    """The layer at a commit, or None when it cannot be read."""
    return read_optional(
        fetch_layer, GNSS_LAYER_FILE, commit, "the GNSS layer is not offered"
    )


def fetch_month_ends(commit: str, folder: str) -> dict[str, Path]:
    """Download the oldest and the newest month file of a table at a commit.

    Args:
        commit: A commit hash.
        folder: The folder of the table, as `CONTEXT_TABLES` gives it.

    Returns:
        The repository path to the local file, for the two files (one when the
        table has one month). Empty when the table has no month file.
    """
    from huggingface_hub import HfApi, hf_hub_download

    pattern = re.compile(rf"{re.escape(folder)}/{MONTH_FILE_PATTERN}")
    names = sorted(
        name
        for name in HfApi().list_repo_files(
            REPO_ID, repo_type="dataset", revision=commit
        )
        if pattern.fullmatch(name)
    )
    return {
        name: Path(hf_hub_download(REPO_ID, name, repo_type="dataset", revision=commit))
        for name in dict.fromkeys(names[:1] + names[-1:])
    }


def column_range(path: Path, column: str) -> tuple[datetime.date, datetime.date]:
    """The smallest and the largest value of a date column, from the statistics.

    Raises:
        UserError: The file has no row group, or a row group has no statistics.
    """
    metadata = pq.ParquetFile(path).metadata
    position = metadata.schema.names.index(column)
    stats = [
        metadata.row_group(index).column(position).statistics
        for index in range(metadata.num_row_groups)
    ]
    if not stats or any(stat is None or not stat.has_min_max for stat in stats):
        raise UserError(f"{path.name}: no statistics for {column}")
    return min(stat.min for stat in stats), max(stat.max for stat in stats)


def day_bounds(files: Mapping[str, Path]) -> tuple[datetime.date, datetime.date]:
    """The first and the newest day of a table from its oldest and newest month file.

    Args:
        files: Repository path (`<table>/<YYYY>-<MM>.parquet`) to local file.
            The oldest name gives the first day, the newest name the newest day.
    """
    names = sorted(files)
    return (
        column_range(files[names[0]], "day")[0],
        column_range(files[names[-1]], "day")[1],
    )


def read_context(
    commit: str,
) -> dict[str, tuple[datetime.date, datetime.date] | None]:
    """The first and the newest day of each context source at a commit.

    A source with no month file at the commit has no entry. The days are
    optional for the dashboard, so a read error is logged and the source gets
    None: it is listed with blank days.
    """
    bounds: dict[str, tuple[datetime.date, datetime.date] | None] = {}
    for name in CONTEXT_TABLES:
        try:
            files = fetch_month_ends(commit, CONTEXT_TABLES[name])
            if files:
                bounds[name] = day_bounds(files)
        except Exception:
            logger.warning(
                "Could not read the month files of %s at %s, its days are blank",
                name,
                commit,
                exc_info=True,
            )
            bounds[name] = None
    return bounds


def read_snapshot(folder: Path) -> Published:
    """Read the bundled snapshot.

    Raises:
        FileNotFoundError: The folder has no `events.parquet`.
    """
    events = pd.read_parquet(folder / EVENTS_FILE)
    info_path = folder / SNAPSHOT_INFO
    info = (
        json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {}
    )
    return Published(
        events=events,
        revision=info.get("revision") or "unknown",
        date=info.get("date", ""),
        from_snapshot=True,
        context=dict.fromkeys(CONTEXT_TABLES),
    )


def load_published(
    revision: str, fallback: Path, last: Published | None = None
) -> Published:
    """Load the published events at a revision, or the best data left when the Hub fails.

    Args:
        revision: A branch, a tag or a commit hash.
        fallback: Folder of the bundled snapshot.
        last: The last good read of this same revision in this process, or None.

    Returns:
        The events and the revision used. When the read from the Hub failed,
        `failure` says if the Hub gave no answer or the data could not be read at
        that revision, and the data is `last` (the same object for the events,
        `from_snapshot` False) when it is given, else the snapshot
        (`from_snapshot` True).

    Raises:
        FileNotFoundError: The Hub failed and the snapshot folder has no file.
    """
    try:
        path, commit, committed = fetch(revision)
        events = pd.read_parquet(path)
    except Exception as error:
        failure = UNREACHABLE if hub_gave_no_answer(error) else UNREADABLE
        if last is not None:
            logger.warning(
                "Could not read %s at %s from the Hub, keeping the last good read "
                "(commit %s)",
                REPO_ID,
                revision,
                last.revision,
                exc_info=True,
            )
            return replace(last, failure=failure)
        logger.warning(
            "Could not read %s at %s from the Hub, reading the snapshot in %s",
            REPO_ID,
            revision,
            fallback,
            exc_info=True,
        )
        return replace(read_snapshot(fallback), failure=failure)
    return Published(
        events,
        commit,
        committed,
        from_snapshot=False,
        quality=read_quality(commit),
        actors=read_actors(commit),
        layer=read_layer(commit),
        context=read_context(commit),
    )


def read_exact(revision: str) -> Published:
    """Read the events and the quality table at a revision, with no fallback.

    Unlike `load_published`, this never gives older data: a page built from a
    snapshot or from the last good read would show old data as new.

    Args:
        revision: A branch, a tag or a commit hash.

    Returns:
        The events and the quality table at the commit of the revision, with the
        date of that commit.

    Raises:
        UserError: The events or the quality table cannot be read. The message
            names the dataset and the revision.
    """
    try:
        path, commit, committed = fetch(revision)
        events = pd.read_parquet(path)
    except Exception as error:
        raise UserError(
            f"Could not read the events of {REPO_ID} at {revision}: {error}"
        ) from error
    try:
        quality = fetch_quality(commit)
    except Exception as error:
        raise UserError(
            f"Could not read {QUALITY_FILE} of {REPO_ID} at {revision} "
            f"(commit {commit}): {error}"
        ) from error
    return Published(events, commit, committed, from_snapshot=False, quality=quality)
