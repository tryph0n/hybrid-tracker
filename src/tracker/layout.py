"""Paths in the raw store, and the name of the alerts file.

Several modules read or write these files, so the names live here and not in a
module of the data run.
"""

QUALITY_PATH = "quality/quality.parquet"
EVENT_IDS_PATH = "quality/event_ids.parquet"
ALERTS_NAME = "alerts.json"


def clean_path(name: str) -> str:
    """Path of the clean table of one source in the raw store."""
    return f"clean/{name}.parquet"


def lineage_path(name: str) -> str:
    """Path of the lineage record of the clean table of one source."""
    return f"clean/{name}.json"


def failure_path(name: str) -> str:
    """Path of the record of the last refresh error of one source."""
    return f"failures/{name}.json"
