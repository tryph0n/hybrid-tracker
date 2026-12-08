"""Paths in the raw store, the names of the published files, and the alerts file.

Several modules read or write these files, so the names live here and not in a
module of the data run.
"""

EVENTS_FILE = "events.parquet"
EVENTS_CSV_FILE = "events.csv"
SOURCES_FILE = "sources.parquet"
QUALITY_FILE = "quality.parquet"
ACTORS_FILE = "threat_actors.parquet"
CARD_FILE = "README.md"
MONTH_FILE_PATTERN = r"\d{4}-\d{2}\.parquet"
"""Regular expression of the name of a month file, `<YYYY>-<MM>.parquet`."""

QUALITY_PATH = "quality/quality.parquet"
EVENT_IDS_PATH = "quality/event_ids.parquet"
ALERTS_NAME = "alerts.json"


def month_file(month: str) -> str:
    """Name of the month file of a context table, `<YYYY>-<MM>.parquet`."""
    return f"{month}.parquet"


def clean_path(name: str) -> str:
    """Path of the clean table of one source in the raw store."""
    return f"clean/{name}.parquet"


def lineage_path(name: str) -> str:
    """Path of the lineage record of the clean table of one source."""
    return f"clean/{name}.json"


def failure_path(name: str) -> str:
    """Path of the record of the last refresh error of one source."""
    return f"failures/{name}.json"
