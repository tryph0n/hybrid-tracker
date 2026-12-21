"""Builders and constants that several Stanford test modules share."""

import json
import re
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import create_autospec

import brotli
import pandas as pd
import pytest
from store_helpers import RecordingBackend

from tracker import cli, clock
from tracker.errors import UserError
from tracker.layout import ALERTS_NAME, QUALITY_PATH, month_path
from tracker.pipeline import quality
from tracker.sources import stanford
from tracker.store import Store
from tracker.summary import SUMMARY_VAR

FIXTURE = (
    Path(__file__).resolve().parent / "fixtures" / "stanford_heatmap.json"
).read_bytes()
DAY = date(2026, 11, 22)
URL = "https://waas-nas.stanford.edu/data/jamming/2026/11/22/heatmap.json"
START = pd.Timestamp("2026-11-24 04:17:00", tz="UTC")
LAST = date(2026, 11, 22)
DAYS = [LAST - timedelta(days=n) for n in range(9, -1, -1)]
FETCH_DAYS = stanford.fetch_days


def heatmap_path(day: date) -> str:
    return stanford.HEATMAP_PATH.format(day=day)


def served(days: dict[date, bytes]) -> dict[str, bytes]:
    return {heatmap_path(day): content for day, content in days.items()}


def changed(low: int) -> bytes:
    return FIXTURE.replace(b'"lowQualityCount":5', f'"lowQualityCount":{low}'.encode())


def seed(store, days: dict[date, bytes]) -> None:
    for day, content in days.items():
        store.save(stanford.make_payload(day, URL, 200, brotli.compress(content), "br"))


def fetcher(days: dict[date, bytes]):
    """A fetch function that serves `days` and leaves out the others (404)."""

    def fetch(requested):
        return [
            stanford.make_payload(day, URL, 200, brotli.compress(days[day]), "br")
            for day in requested
            if day in days
        ]

    return fetch


def month_table(store, month: str) -> pd.DataFrame:
    return pd.read_parquet(store.backend.root / month_path(stanford.SOURCE, month))


def set_clock(monkeypatch, days_later: int) -> date:
    now = START + pd.Timedelta(days=days_later)
    monkeypatch.setattr(clock, "utc_now", lambda: now)
    return now.date()


def stanford_store(tmp_path, monkeypatch) -> Store:
    """A local store with ten stored days and the month file, the clock at `START`."""
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(tmp_path / "store"))
    monkeypatch.delenv(SUMMARY_VAR, raising=False)
    set_clock(monkeypatch, 0)
    store = Store(RecordingBackend(tmp_path / "store"))
    seed(store, {day: FIXTURE for day in DAYS})
    stanford.write_months(store, {stanford.month_of(LAST)})
    store.backend.commits.clear()
    return store


def run_day(
    store,
    monkeypatch,
    days_later: int,
    served: list[date] | dict[date, bytes],
    refused: bool = False,
) -> list[dict]:
    """One scheduled run: catch up, write the month files, run `tracker quality`.

    Args:
        store: The store that holds the raw files.
        monkeypatch: The pytest fixture that sets the clock.
        days_later: The days from `START` to this run.
        served: The days that the server has, with the file of each (the
            fixture for a list).
        refused: The mapping refuses a file of this run, as `ingest` sees it.
    """
    today = set_clock(monkeypatch, days_later)
    files = served if isinstance(served, dict) else {day: FIXTURE for day in served}
    lines = stanford.catch_up(store, today, fetcher(files))
    months = stanford.fetched_months(lines)
    if refused:
        with pytest.raises(UserError, match="above totalAircraftCount"):
            stanford.write_months(store, months)
    else:
        stanford.write_months(store, months)
    cli.main(["quality", "--out", str(store.backend.root.parent / "out")])
    return lines


def quality_rows(store) -> pd.DataFrame:
    table = quality.read_table(store, QUALITY_PATH)
    return table[table["source"] == stanford.SOURCE].reset_index(drop=True)


def read_alerts(store) -> dict[str, list[str]]:
    path = store.backend.root.parent / "out" / ALERTS_NAME
    entries = json.loads(path.read_text(encoding="utf-8"))
    return {
        name: [item["cause"] for item in entry["causes"]]
        for name, entry in entries.items()
        if entry["causes"]
    }


def bad(day_file: bytes) -> bytes:
    return day_file.replace(b'"lowQualityCount":8', b'"lowQualityCount":93')


def all_zero() -> bytes:
    """The fixture with every row at 0 aircraft."""
    document = json.loads(FIXTURE)
    for row in document["data"]:
        row["lowQualityCount"] = row["totalAircraftCount"] = 0
    return json.dumps(document).encode()


def listed_days(text: str) -> list[str]:
    return re.findall(r"^- \d{4}-\d{2}-\d{2}: \d+$", text, re.MULTILINE)


def in_area_rows() -> int:
    return len(stanford.reduce_day(DAY, FIXTURE).table)


def fake_fetch_days(monkeypatch, side_effect: Callable | BaseException):
    """Replace `stanford.fetch_days` with a fake that has its real signature."""
    fake = create_autospec(FETCH_DAYS, side_effect=side_effect)
    monkeypatch.setattr(stanford, "fetch_days", fake)
