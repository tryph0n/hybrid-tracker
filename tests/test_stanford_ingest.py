"""The Stanford source in the registry: ingest, rebuild and `--if-missing`."""

import dataclasses
from datetime import date

import pandas as pd
import pytest
from stanford_helpers import FIXTURE, fake_fetch_days, fetcher, month_table

from tracker import clock, records
from tracker.errors import UserError
from tracker.layout import clean_path, lineage_path
from tracker.pipeline import ingest
from tracker.sources import SOURCES, stanford
from tracker.sources.base import ContextSource
from tracker.store import LocalBackend, Store

pytestmark = pytest.mark.disable_socket

TODAY = date(2026, 11, 24)
MONTH_FILE = "clean/stanford/2026-11.parquet"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    now = pd.Timestamp("2026-11-24 04:17:00", tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


@pytest.fixture
def local(tmp_path):
    return Store(LocalBackend(tmp_path))


def serve(monkeypatch) -> list[list]:
    """Make the fetch serve the fixture for each day asked, and record the days."""
    asked: list[list] = []

    def serve_days(days, skip_missing=False):
        asked.append(list(days))
        return fetcher({day: FIXTURE for day in days})(days)

    fake_fetch_days(monkeypatch, serve_days)
    return asked


def test_an_ingest_writes_the_month_files_and_the_record_and_no_event_table(
    local, monkeypatch
):
    serve(monkeypatch)

    ingest.ingest(stanford.SOURCE, local)

    assert set(month_table(local, "2026-11")["day"]) == {TODAY}
    record = records.read_lineage(stanford.SOURCE, local)
    assert [p["name"] for p in record["payloads"]] == ["heatmap-2026-11-24.json.br"]
    assert local.backend.read(clean_path(stanford.SOURCE)) is None


def test_a_rebuild_writes_the_month_files_again_and_keeps_the_record(
    local, monkeypatch
):
    serve(monkeypatch)
    ingest.ingest(stanford.SOURCE, local)
    record = local.backend.read(lineage_path(stanford.SOURCE))
    month = local.backend.read(MONTH_FILE)
    (local.backend.root / MONTH_FILE).unlink()

    ingest.rebuild(stanford.SOURCE, local)
    ingest.rebuild(None, local)

    assert local.backend.read(MONTH_FILE) == month
    assert local.backend.read(lineage_path(stanford.SOURCE)) == record
    assert local.backend.read(clean_path(stanford.SOURCE)) is None


def test_a_rebuild_of_the_source_with_no_stored_day_fails(local):
    with pytest.raises(UserError, match="stanford: no stored payload"):
        ingest.rebuild(stanford.SOURCE, local)


def test_if_missing_finds_the_month_files_and_skips_the_fetch(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(tmp_path / "store"))
    asked = serve(monkeypatch)
    ingest.run(stanford.SOURCE)
    assert len(asked) == 1

    ingest.run(stanford.SOURCE, if_missing=True)
    assert len(asked) == 1

    (tmp_path / "store" / MONTH_FILE).unlink()
    ingest.run(stanford.SOURCE, if_missing=True)
    assert len(asked) == 2
    assert (tmp_path / "store" / MONTH_FILE).exists()


class SecondContext(ContextSource):
    """A context source other than Stanford, which records the calls it gets."""

    key = "second"
    table = "second_table"

    def __init__(self, stored_days: bool = True, table_written: bool = True):
        self.calls: list[str] = []
        self.stored_days = stored_days
        self.table_written = table_written

    def ingest(self, store):
        self.calls.append("ingest")

    def rebuild(self, store):
        self.calls.append("rebuild")
        return self.stored_days

    def has_table(self, store):
        self.calls.append("has_table")
        return self.table_written


def register_second(monkeypatch, **options) -> SecondContext:
    """Add a second context source to the registry and forbid the Stanford steps."""

    def forbidden(*args, **kwargs):
        raise AssertionError("the ingest called a Stanford function")

    for step in ("ingest_days", "rebuild_months", "has_table"):
        monkeypatch.setattr(stanford, step, forbidden)
    adapter = SecondContext(**options)
    monkeypatch.setitem(
        SOURCES,
        "second",
        dataclasses.replace(SOURCES[stanford.SOURCE], adapter=adapter),
    )
    return adapter


def test_ingest_calls_the_ingest_of_a_context_adapter(local, monkeypatch):
    adapter = register_second(monkeypatch)

    ingest.ingest("second", local)

    assert adapter.calls == ["ingest"]


def test_rebuild_calls_the_rebuild_of_a_context_adapter_and_stops_when_it_has_no_day(
    local, monkeypatch
):
    adapter = register_second(monkeypatch, stored_days=False)

    with pytest.raises(UserError, match="second: no stored payload"):
        ingest.rebuild("second", local)

    assert adapter.calls == ["rebuild"]


@pytest.mark.parametrize(
    ("table_written", "lineage_written", "expected"),
    [(True, True, True), (False, True, False), (True, False, False)],
    ids=["both", "no-table", "no-lineage"],
)
def test_has_clean_table_asks_the_context_adapter_and_the_lineage(
    local, monkeypatch, table_written, lineage_written, expected
):
    adapter = register_second(monkeypatch, table_written=table_written)
    if lineage_written:
        local.backend.commit({lineage_path("second"): b"{}"}, "lineage")

    assert ingest.has_clean_table("second", local) is expected
    assert adapter.calls == ["has_table"]
