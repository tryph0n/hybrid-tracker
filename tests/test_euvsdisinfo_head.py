"""The head read of the EUvsDisinfo cases into the raw store, with a fake client."""

import json

import pandas as pd
import pytest

from tracker import clock
from tracker.errors import UserError
from tracker.records import DOWNLOAD_MARK
from tracker.sources.euvsdisinfo import (
    DEADLINE,
    HEAD_GAP,
    SOURCE,
    ToolAnswer,
    head_read,
    newest_stored_day,
    stored_cases,
)
from tracker.store import LocalBackend, Payload, Store

DAY = 86400
# 2026-12-01 00:00:00 UTC, the newest stored day in these tests.
NEWEST = 1796083200
# The cut-off is 2026-11-01, 30 days before the newest stored day.
CUTOFF = NEWEST - 30 * DAY


@pytest.fixture(autouse=True)
def run_at_noon(monkeypatch):
    now = pd.Timestamp("2026-12-09 12:00:00", tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


class CountingBackend(LocalBackend):
    def __init__(self, root):
        super().__init__(root)
        self.commits = 0
        self.file_counts = []

    def commit(self, files, message):
        self.commits += 1
        self.file_counts.append(len(files))
        super().commit(files, message)


@pytest.fixture
def store(tmp_path):
    return Store(CountingBackend(tmp_path))


def case(name, date=NEWEST):
    return {"id": name, "date": date}


def body(cases):
    result = {"content": [], "structuredContent": {"cases": cases}}
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()


class Fake:
    """A list of cases, newest first, with the signature of `call_cases`."""

    def __init__(self, cases, on_call=None):
        self.cases = cases
        self.offsets = []
        self.on_call = on_call

    def __call__(self, limit, offset, *, context=None, deadline=DEADLINE):
        self.offsets.append(offset)
        page = self.cases[offset : offset + limit]
        if self.on_call:
            self.on_call(self, offset)
        return ToolAnswer(page, body(page))


def seed(store, cases):
    store.save(
        Payload(SOURCE, "cases-0.json", body(cases), "cases?limit=100&offset=0", 200)
    )


def stored_ids(store):
    ids = set()
    for line in store.payloads(SOURCE):
        content = store.backend.read(line["path"])
        ids |= {
            c["id"] for c in json.loads(content)["result"]["structuredContent"]["cases"]
        }
    return ids


def test_empty_store_reads_30_pages_from_offset_0_in_one_commit_with_no_error(store):
    fake = Fake([case(f"c{i}") for i in range(3100)])

    lines = head_read(store, fake)

    assert fake.offsets == list(range(0, 3000, 100))
    assert [line["name"] for line in lines] == [f"cases-{o}.json" for o in fake.offsets]
    assert len(store.payloads(SOURCE)) == 30
    assert store.backend.commits == 1


def test_empty_store_stops_at_the_page_with_a_case_before_2022(store):
    cases = [case(f"c{i}") for i in range(250)]
    cases[150] = case("old", 1640995199)
    fake = Fake(cases)

    head_read(store, fake)

    assert fake.offsets == [0, 100]


def test_stored_cases_stop_the_read_at_the_first_page_before_the_cutoff(store):
    seed(store, [case("seen")])
    cases = [case(f"c{i}") for i in range(450)]
    cases[150] = case("on-cutoff", CUTOFF)
    cases[250] = case("before-cutoff", CUTOFF - DAY)
    cases[350] = case("also-before", CUTOFF - 2 * DAY)
    fake = Fake(cases)

    head_read(store, fake)

    assert fake.offsets == [0, 100, 200]
    assert len(store.manifest(SOURCE)) == 4


def test_page_cap_with_stored_cases_saves_the_pages_then_fails_without_download_mark(
    store,
):
    seed(store, [case("seen")])
    fake = Fake([case(f"c{i}") for i in range(3100)])

    with pytest.raises(OSError, match="page cap before the cut-off") as raised:
        head_read(store, fake)

    assert str(raised.value) == HEAD_GAP
    assert not hasattr(raised.value, DOWNLOAD_MARK)
    assert len(fake.offsets) == 30
    assert len(store.manifest(SOURCE)) == 31
    assert len(store.payloads(SOURCE)) == 31


def test_run_with_no_new_case_still_adds_a_manifest_line_for_offset_0(store):
    page = [case("a"), case("old", CUTOFF - DAY)]
    seed(store, page)

    head_read(store, Fake(page))

    lines = store.manifest(SOURCE)
    assert [(line["name"], line["stored"]) for line in lines] == [
        ("cases-0.json", True),
        ("cases-0.json", False),
    ]


def test_failed_call_at_the_second_page_saves_nothing_and_carries_the_download_mark(
    store,
):
    def fail_at_second_page(fake, offset):
        if offset == 100:
            raise OSError("euvsdisinfo cases, read: HTTP 502")

    fake = Fake([case(f"c{i}") for i in range(3100)], fail_at_second_page)

    with pytest.raises(OSError, match="HTTP 502") as raised:
        head_read(store, fake)

    assert getattr(raised.value, DOWNLOAD_MARK) is True
    assert store.manifest(SOURCE) == []
    assert store.backend.commits == 0


def test_list_that_grows_during_the_run_leaves_no_case_of_the_list_unstored(store):
    seed(store, [case("seen")])
    cases = [case(f"c{i}") for i in range(120)]
    cases += [case(f"old{i}", CUTOFF - DAY) for i in range(10)]
    first_list = [c["id"] for c in cases if c["date"] >= CUTOFF]

    def grow_after_first_call(fake, offset):
        if offset == 0:
            fake.cases[:0] = [case(f"new{i}") for i in range(5)]

    fake = Fake(cases, grow_after_first_call)

    head_read(store, fake)

    assert fake.offsets == [0, 100]
    assert set(first_list) <= stored_ids(store)


def test_payload_url_names_the_tool_and_the_paging_and_no_address(store):
    cases = [case(f"c{i}") for i in range(250)]
    cases[249] = case("old", CUTOFF - DAY)
    seed(store, [case("seen")])

    lines = head_read(store, Fake(cases))

    assert [line["url"] for line in lines] == [
        "cases?limit=100&offset=0",
        "cases?limit=100&offset=100",
        "cases?limit=100&offset=200",
    ]


def test_empty_page_ends_the_read_with_no_error_and_is_saved(store):
    seed(store, [case("seen")])
    fake = Fake([case(f"c{i}") for i in range(100)])

    lines = head_read(store, fake)

    assert fake.offsets == [0, 100]
    assert [line["name"] for line in lines] == ["cases-0.json", "cases-100.json"]


def test_refused_date_stops_the_run_with_no_mark_and_saves_nothing(store):
    fake = Fake([case("c0"), case("bad", 946684799)])

    with pytest.raises(UserError, match="outside") as raised:
        head_read(store, fake)

    assert not hasattr(raised.value, DOWNLOAD_MARK)
    assert store.manifest(SOURCE) == []


def test_stored_case_that_is_not_an_object_stops_the_run_with_a_user_error(store):
    seed(store, ["not a case"])

    with pytest.raises(UserError):
        head_read(store, Fake([]))


def test_newest_stored_day_comes_from_the_latest_version_of_each_page(store):
    day = NEWEST - 5 * DAY
    for name, date in [
        ("cases-0.json", NEWEST),
        ("cases-100.json", day),
        ("cases-0.json", day - DAY),
    ]:
        store.save(Payload(SOURCE, name, body([case("c", date)]), "cases", 200))

    assert newest_stored_day(store).isoformat() == "2026-11-26"


def message(title):
    result = {
        "content": [],
        "structuredContent": {"cases": [{"id": "a", "title": title}]},
    }
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}, ensure_ascii=False)


@pytest.mark.parametrize(
    "stream",
    [
        f"event: message\ndata: {message('a b')}\n\n".encode(),
        (
            "event: message\ndata: "
            + message("t")
            .replace('"result"', '\n"result"')
            .replace("\n", "\ndata: ", 1)
            + "\n\n"
        ).encode(),
    ],
    ids=["line-separator-in-a-title", "message-on-two-data-lines"],
)
def test_stored_event_stream_gives_the_cases_as_the_live_client_reads_it(stream):
    assert [c["id"] for c in stored_cases(stream)] == ["a"]
