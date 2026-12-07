"""Which failures of a live or static source are an alert cause.

A live source whose download fails has no cause from the failure itself: the
three-day rule covers it. A refresh that fails after a successful download is a
cause at the first run, and stays until a refresh succeeds. A static source takes
any failed refresh as a cause.
"""

import dataclasses
import json
from collections.abc import Callable
from dataclasses import dataclass
from unittest.mock import create_autospec

import pandas as pd
import pytest
from conftest import recorded_payloads
from test_ingest import serve_recorded
from test_stanford import FIXTURE, fetcher
from test_stanford_quality import bad

from tracker import cli, clock, ingest, quality, sources, stanford
from tracker.store import LocalBackend, Payload, Store, open_store

pytestmark = pytest.mark.disable_socket

START = "2026-03-05 10:00:00"
EODI = sources.SOURCES["eodi"]
LEIDEN = sources.SOURCES["leiden"]
FETCH_DAYS = stanford.fetch_days


def set_clock(monkeypatch, days_later: float) -> None:
    now = pd.Timestamp(START, tz="UTC") + pd.Timedelta(days=days_later)
    monkeypatch.setattr(clock, "utc_now", lambda: now)


def set_eodi(monkeypatch, extract: Callable, normalize: Callable | None = None):
    source = dataclasses.replace(EODI, extract=extract)
    if normalize is not None:
        source = dataclasses.replace(source, normalize=normalize)
    monkeypatch.setitem(sources.SOURCES, "eodi", source)


def eodi_good(monkeypatch):
    files = recorded_payloads("eodi")
    set_eodi(
        monkeypatch,
        lambda: [
            Payload("eodi", n, c, f"https://e/{n}", 200) for n, c in files.items()
        ],
    )


def eodi_download_fails(monkeypatch):
    def extract():
        raise RuntimeError("HTTP 500")

    set_eodi(monkeypatch, extract)


def eodi_mapping_fails(monkeypatch):
    eodi_good(monkeypatch)

    def broken(files):
        raise ValueError("Unknown category 'balloon'")

    set_eodi(monkeypatch, sources.SOURCES["eodi"].extract, broken)


def fake_fetch_days(monkeypatch, side_effect: Callable):
    """Replace `stanford.fetch_days` with a fake that has its real signature."""
    fake = create_autospec(FETCH_DAYS, side_effect=side_effect)
    monkeypatch.setattr(stanford, "fetch_days", fake)


def serve_days(monkeypatch, content: bytes):
    fake_fetch_days(
        monkeypatch,
        lambda days, *args, **kwargs: fetcher({day: content for day in days})(days),
    )


def stanford_download_fails(monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError("HTTP 500")

    fake_fetch_days(monkeypatch, refuse)


@dataclass(frozen=True)
class Live:
    name: str
    good: Callable
    download_fails: Callable
    download_error: str
    mapping_fails: Callable
    mapping_error: str


EODI_LIVE = Live(
    "eodi",
    eodi_good,
    eodi_download_fails,
    "RuntimeError: HTTP 500",
    eodi_mapping_fails,
    "ValueError: Unknown category 'balloon'",
)
STANFORD_LIVE = Live(
    "stanford",
    lambda mp: serve_days(mp, FIXTURE),
    stanford_download_fails,
    "OSError: HTTP 500",
    lambda mp: serve_days(mp, bad(FIXTURE)),
    "UserError",
)
LIVE = pytest.mark.parametrize("live", [EODI_LIVE, STANFORD_LIVE], ids=lambda x: x.name)


@pytest.fixture
def summary(tmp_path, monkeypatch):
    path = tmp_path / "summary.md"
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(tmp_path / "store"))
    monkeypatch.setenv(quality.SUMMARY_VAR, str(path))
    set_clock(monkeypatch, 0)
    return path


@pytest.fixture
def start(summary, monkeypatch):
    """A good `tracker ingest live` of the live sources at the start time (`cedb` from its recorded workbook)."""
    for live in (EODI_LIVE, STANFORD_LIVE):
        live.good(monkeypatch)
    serve_recorded(monkeypatch, "cedb")
    cli.main(["ingest", "live"])


def ingest_at(monkeypatch, days_later: float, live: Live, step: Callable) -> None:
    for other in (EODI_LIVE, STANFORD_LIVE):
        other.good(monkeypatch)
    serve_recorded(monkeypatch, "cedb")
    step(monkeypatch)
    set_clock(monkeypatch, days_later)
    cli.main(["ingest", "live"])


def alert_of(tmp_path, name: str) -> dict:
    """Run `tracker quality` and give the entry of a source in `alerts.json`."""
    out = tmp_path / "out"
    quality.run(open_store(), out)
    entries = json.loads((out / quality.ALERTS_NAME).read_text(encoding="utf-8"))
    return entries.get(name, {"causes": [], "download_error": None})


def cause_texts(entry: dict) -> list[str]:
    return [item["cause"] for item in entry["causes"]]


@LIVE
def test_a_failed_download_is_no_cause_and_the_summary_names_it(
    live, start, summary, tmp_path, monkeypatch
):
    ingest_at(monkeypatch, 1, live, live.download_fails)
    assert f"`{live.name}`: {live.download_error}" in summary.read_text()

    entry = alert_of(tmp_path, live.name)

    assert entry == {"causes": [], "download_error": live.download_error}
    table = quality.read_table(open_store(), quality.QUALITY_PATH)
    assert table is not None
    assert table[table["source"] == live.name]["cause"].isna().all()


@LIVE
def test_downloads_that_fail_for_more_than_three_days_give_the_three_day_cause(
    live, start, tmp_path, monkeypatch
):
    for days_later in (1, 2, 3.5):
        ingest_at(monkeypatch, days_later, live, live.download_fails)
    last_fetch = pd.Timestamp(START, tz="UTC").isoformat()

    entry = alert_of(tmp_path, live.name)

    assert cause_texts(entry) == [
        f"no successful fetch since {last_fetch} (more than 3 days)"
    ]
    assert entry["download_error"] == live.download_error


def test_a_failed_download_of_a_static_source_is_a_cause_at_the_first_run(
    summary, tmp_path, monkeypatch
):
    def extract():
        raise RuntimeError("HTTP 500")

    eodi_good(monkeypatch)
    serve_days(monkeypatch, FIXTURE)
    serve_recorded(monkeypatch, "cedb")
    serve_recorded(monkeypatch, "eurepoc")
    monkeypatch.setitem(
        sources.SOURCES, "leiden", dataclasses.replace(LEIDEN, extract=extract)
    )
    monkeypatch.setattr(ingest, "REFERENCES", {})
    cli.main(["ingest", "live"])
    cli.main(["ingest", "static"])

    entry = alert_of(tmp_path, "leiden")

    assert "refresh failed: RuntimeError: HTTP 500" in cause_texts(entry)
    assert entry["download_error"] is None


@LIVE
def test_a_mapping_error_is_a_cause_at_the_first_run_until_a_refresh_succeeds(
    live, start, tmp_path, monkeypatch
):
    ingest_at(monkeypatch, 1, live, live.mapping_fails)

    entry = alert_of(tmp_path, live.name)

    (cause,) = cause_texts(entry)
    assert cause.startswith("refresh failed: ")
    assert live.mapping_error in cause
    assert entry["download_error"] is None

    ingest_at(monkeypatch, 2, live, live.good)

    assert alert_of(tmp_path, live.name)["causes"] == []


@LIVE
def test_a_failed_download_keeps_the_cause_of_the_earlier_mapping_error(
    live, start, tmp_path, monkeypatch
):
    ingest_at(monkeypatch, 1, live, live.mapping_fails)
    first = alert_of(tmp_path, live.name)
    ingest_at(monkeypatch, 2, live, live.download_fails)

    entry = alert_of(tmp_path, live.name)

    assert cause_texts(entry) == cause_texts(first)
    assert entry["download_error"] == live.download_error
    failed_at = pd.Timestamp(START, tz="UTC") + pd.Timedelta(days=1)
    assert [item["at"] for item in entry["causes"]] == [failed_at.isoformat()]
    row = quality.read_table(open_store(), quality.QUALITY_PATH)
    assert row is not None
    cause = row[row["source"] == live.name]["cause"].iloc[-1]
    assert cause == cause_texts(entry)[0]
    assert failed_at.isoformat() not in cause

    ingest_at(monkeypatch, 3, live, live.good)

    assert alert_of(tmp_path, live.name)["causes"] == []


def test_a_first_run_with_no_day_published_is_a_failed_download(
    summary, tmp_path, monkeypatch
):
    eodi_good(monkeypatch)
    serve_recorded(monkeypatch, "cedb")
    fake_fetch_days(monkeypatch, lambda days, *args, **kwargs: [])
    cli.main(["ingest", "live"])

    record = ingest.read_failure("stanford", open_store())
    entry = alert_of(tmp_path, "stanford")

    assert record is not None and record["download"] is True
    assert entry["download_error"].startswith("OSError: stanford: no heatmap")
    assert not any(c.startswith("refresh failed") for c in cause_texts(entry))


def test_a_record_with_no_download_field_counts_as_a_failure_after_the_download(
    tmp_path,
):
    store = Store(LocalBackend(tmp_path / "store"))
    old = {
        "source": "eodi",
        "error": "ValueError: bad file",
        "failed_at": "2026-03-05T10:00:00+00:00",
    }
    store.backend.commit(
        {ingest.failure_path("eodi"): ingest.encode_lineage(old)}, "old record"
    )

    record = ingest.read_failure("eodi", store)

    assert record is not None
    assert record["download"] is False
    assert record["refresh_error"] == "ValueError: bad file"
    assert record["refresh_failed_at"] == "2026-03-05T10:00:00+00:00"
