"""The full read of the EUvsDisinfo cases and the choice of the read, with a fake client."""

import pandas as pd
import pytest
from store_helpers import RecordingBackend
from test_euvsdisinfo_head import (
    Fake,
    body,
    case,
    stored_ids,
)

from tracker import clock
from tracker.errors import UserError
from tracker.records import DOWNLOAD_MARK
from tracker.sources.euvsdisinfo import (
    FULL_CAP,
    FULL_TIME,
    SOURCE,
    fetch_pages,
    full_read,
    latest_full_read,
)
from tracker.store import Payload, Store

BEFORE_2022 = 1640995199
FIRST_2022 = 1640995200
RUN = pd.Timestamp("2026-12-09 12:00:00", tz="UTC")
START = "2026-12-09T12:00:00Z"


@pytest.fixture(autouse=True)
def run_at_noon(monkeypatch):
    monkeypatch.setattr(clock, "utc_now", lambda: RUN)


@pytest.fixture
def store(tmp_path):
    return Store(RecordingBackend(tmp_path))


def recent(count):
    return [case(f"c{i}") for i in range(count)]


def seed_page(store, query):
    url = f"cases?limit=100&offset=0{query}"
    store.save(Payload(SOURCE, "cases-0.json", body([case("seen")]), url, 200))


def kinds(lines):
    return {"full_read" in line["url"] for line in lines}


@pytest.mark.parametrize(
    ("seeded", "expected_full"),
    [
        (None, True),
        ("&full_read=2026-12-02T12:00:01Z&end=1", False),
        ("&full_read=2026-12-02T12:00:00Z&end=1", True),
    ],
    ids=["nothing-stored", "7-days-less-1-second", "exactly-7-days"],
)
def test_run_is_a_full_read_unless_a_complete_one_started_less_than_7_days_ago(
    store, seeded, expected_full
):
    if seeded:
        seed_page(store, seeded)

    lines = fetch_pages(store, Fake(recent(3)))

    assert kinds(lines) == {expected_full}


@pytest.mark.parametrize(
    "cases",
    [
        recent(199) + [case("old", BEFORE_2022)] + recent(50),
        recent(150),
        recent(40) + [case("old", BEFORE_2022)] + recent(89),
        recent(99) + [case("first-day", FIRST_2022)] + recent(50),
    ],
    ids=[
        "last-case-before-2022",
        "page-under-100-cases",
        "old-case-not-last",
        "last-case-on-2022-01-01",
    ],
)
def test_full_read_ends_at_the_end_page_and_latest_full_read_returns_its_pages(
    store, cases
):
    fake = Fake(cases)

    full_read(store, fake, RUN)

    assert fake.offsets == [0, 100]
    found = latest_full_read(store)
    assert found.start == RUN
    assert [page.name for page in found.pages] == ["cases-0.json", "cases-100.json"]


def test_more_than_100_pages_store_100_in_two_saves_then_fail_without_download_mark(
    store,
):
    fake = Fake(recent(10100))

    with pytest.raises(OSError) as raised:
        full_read(store, fake, RUN)

    assert str(raised.value) == FULL_CAP
    assert not hasattr(raised.value, DOWNLOAD_MARK)
    assert len(fake.offsets) == 100
    assert len(store.payloads(SOURCE)) == 100
    assert len(store.backend.commits) == 2
    assert max(len(files) for files in store.backend.commits) <= 51
    assert latest_full_read(store) is None


def test_refused_last_case_of_a_full_page_raises_and_keeps_the_earlier_save(store):
    fake = Fake(recent(5000 + 99) + [case("refused", "2026-12-08")])

    with pytest.raises(UserError) as raised:
        full_read(store, fake, RUN)

    assert not hasattr(raised.value, DOWNLOAD_MARK)
    assert fake.offsets[-1] == 5000
    assert len(store.backend.commits) == 1
    assert len(store.payloads(SOURCE)) == 50
    assert latest_full_read(store) is None


def test_no_call_starts_after_8_minutes_and_the_pages_read_are_stored(
    store, monkeypatch
):
    now = [RUN]
    monkeypatch.setattr(clock, "utc_now", lambda: now[0])

    def one_minute(fake, offset):
        now[0] += pd.Timedelta(minutes=1)

    fake = Fake(recent(3000), one_minute)

    with pytest.raises(OSError) as raised:
        full_read(store, fake, RUN)

    assert str(raised.value) == FULL_TIME
    assert not hasattr(raised.value, DOWNLOAD_MARK)
    assert fake.offsets == list(range(0, 800, 100))
    assert len(store.payloads(SOURCE)) == 8
    assert latest_full_read(store) is None


def test_failed_call_at_the_third_page_stores_two_pages_and_fails_without_mark(store):
    def fail_at_third_page(fake, offset):
        if offset == 200:
            raise OSError("euvsdisinfo cases, read: HTTP 502")

    fake = Fake(recent(3000), fail_at_third_page)

    with pytest.raises(OSError, match="stopped at page 3: .*HTTP 502") as raised:
        full_read(store, fake, RUN)

    assert not hasattr(raised.value, DOWNLOAD_MARK)
    assert [line["name"] for line in store.payloads(SOURCE)] == [
        "cases-0.json",
        "cases-100.json",
    ]
    assert latest_full_read(store) is None


def test_failed_call_at_the_first_page_stores_nothing_and_carries_the_download_mark(
    store,
):
    def fail(fake, offset):
        raise OSError("euvsdisinfo cases, read: HTTP 502")

    with pytest.raises(OSError, match="HTTP 502") as raised:
        full_read(store, Fake(recent(300), fail), RUN)

    assert getattr(raised.value, DOWNLOAD_MARK) is True
    assert store.manifest(SOURCE) == []


def test_latest_full_read_is_none_with_only_head_pages_or_an_incomplete_full_read(
    store,
):
    assert latest_full_read(store) is None
    seed_page(store, "")
    seed_page(store, "&full_read=2026-12-01T12:00:00Z")

    assert latest_full_read(store) is None


def test_latest_full_read_ignores_a_newer_incomplete_one(store):
    seed_page(store, "&full_read=2026-12-01T12:00:00Z&end=1")
    seed_page(store, "&full_read=2026-12-05T12:00:00Z")

    assert latest_full_read(store).start == pd.Timestamp("2026-12-01T12:00:00Z")


def test_latest_full_read_refuses_a_start_time_that_is_no_time(store):
    seed_page(store, "&full_read=not-a-time&end=1")

    with pytest.raises(UserError, match="no time"):
        latest_full_read(store)


def test_latest_full_read_gives_the_stored_file_of_a_page_that_was_identical(store):
    cases = recent(150)
    first = full_read(store, Fake(cases), RUN)
    second = full_read(store, Fake(cases), RUN + pd.Timedelta(days=1))

    assert {line["stored"] for line in second} == {False}
    found = latest_full_read(store)
    assert found.start == RUN + pd.Timedelta(days=1)
    assert [page.path for page in found.pages] == [line["path"] for line in first]


def test_list_that_grows_during_the_full_read_leaves_no_case_unstored(store):
    cases = recent(150) + [case("old", BEFORE_2022)]
    original = {c["id"] for c in cases}

    def grow(fake, offset):
        if offset == 0:
            fake.cases[0:0] = [case(f"new{i}") for i in range(5)]

    full_read(store, Fake(cases, grow), RUN)

    assert stored_ids(store) == original


def test_stored_pages_name_the_start_time_and_no_server_address(store, monkeypatch):
    monkeypatch.setenv("EUVSDISINFO_API_URL", "https://secret.example/mcp")

    lines = full_read(store, Fake(recent(150)), RUN)

    assert [line["url"] for line in lines] == [
        f"cases?limit=100&offset=0&full_read={START}",
        f"cases?limit=100&offset=100&full_read={START}&end=1",
    ]
