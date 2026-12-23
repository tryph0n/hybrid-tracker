"""Paths in the raw store, the names of the published files, and the alerts file.

Several modules read or write these files, so the names live here and not in a
module of the data run.
"""

EVENTS_FILE = "events.parquet"
EVENTS_CSV_FILE = "events.csv"
SOURCES_FILE = "sources.parquet"
QUALITY_FILE = "quality.parquet"
ACTORS_FILE = "threat_actors.parquet"
GNSS_LAYER_FILE = "gnss_layer.parquet"
CARD_FILE = "README.md"
MONTH_FILE_PATTERN = r"\d{4}-\d{2}\.parquet"
"""Regular expression of the name of a month file, `<YYYY>-<MM>.parquet`."""
CLEAN_DIR = "clean"
"""Folder of the clean tables in the raw store."""
MONTH_FILE_PATH_PATTERN = rf"{CLEAN_DIR}/[^/]+/{MONTH_FILE_PATTERN}"
"""Regular expression of the path of a month file of any context table. The store
reads these folders with one listing, so `month_path` must match it."""

QUALITY_PATH = "quality/quality.parquet"
EVENT_IDS_PATH = "quality/event_ids.parquet"
ALERTS_NAME = "alerts.json"


def month_file(month: str) -> str:
    """Name of the month file of a context table, `<YYYY>-<MM>.parquet`."""
    return f"{month}.parquet"


def context_folder(name: str) -> str:
    """Folder of the month files of the context table of one source."""
    return f"{CLEAN_DIR}/{name}"


def month_path(name: str, month: str) -> str:
    """Path of one month file of the context table of one source, month as `YYYY-MM`."""
    return f"{context_folder(name)}/{month_file(month)}"


def clean_path(name: str) -> str:
    """Path of the clean table of one source in the raw store."""
    return f"{CLEAN_DIR}/{name}.parquet"


def lineage_path(name: str) -> str:
    """Path of the lineage record of the clean table of one source."""
    return f"{CLEAN_DIR}/{name}.json"


def failure_path(name: str) -> str:
    """Path of the record of the last refresh error of one source."""
    return f"failures/{name}.json"
