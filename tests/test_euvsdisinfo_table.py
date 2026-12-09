"""The choice of the cases of the EUvsDisinfo table from stored pages with fetch times."""

import pandas as pd
import pytest
from test_euvsdisinfo_head import CountingBackend, body

from tracker import clock
from tracker.sources.euvsdisinfo import SOURCE, table_cases
from tracker.store import Payload, Store

FIRST_2022 = 1640995200
JUNE_1 = 1780272000
JUNE_2 = JUNE_1 + 86400


@pytest.fixture
def store(tmp_path):
    return Store(CountingBackend(tmp_path))


def case(case_id, day=JUNE_1, title="t"):
    return {
        "id": case_id,
        "date": day,
        "title": title,
        "url": f"https://euvsdisinfo.eu/report/{case_id}",
    }


def put(store, monkeypatch, hour, name, cases, query=""):
    now = pd.Timestamp(f"2026-12-09 {hour:02d}:00:00", tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)
    offset = name.removeprefix("cases-").removesuffix(".json")
    url = f"cases?limit=100&offset={offset}{query}"
    store.save(Payload(SOURCE, name, body(cases), url, 200))


def full(hour, end=True):
    return f"&full_read=2026-12-09T{hour:02d}:00:00Z" + ("&end=1" if end else "")


def titles(store):
    return {row["case_id"]: row["title"] for row in table_cases(store).rows}


def test_case_in_an_older_full_read_or_a_page_before_the_newest_start_leaves_the_table(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("gone"), case("kept")], full(1))
    put(store, monkeypatch, 2, "cases-300.json", [case("early-head")])
    put(store, monkeypatch, 3, "cases-0.json", [case("kept")], full(3))

    assert set(titles(store)) == {"kept"}


def test_page_after_the_full_read_start_keeps_its_case_when_a_newer_version_drops_it(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("old")], full(1))
    put(store, monkeypatch, 2, "cases-0.json", [case("new"), case("old")])
    put(store, monkeypatch, 3, "cases-0.json", [case("old")])

    assert set(titles(store)) == {"old", "new"}


def test_page_of_the_full_read_that_was_not_stored_gives_the_cases_of_its_earlier_file(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("a")], full(1, end=False))
    put(store, monkeypatch, 1, "cases-100.json", [case("b")], full(1))
    put(store, monkeypatch, 2, "cases-0.json", [case("a")], full(2, end=False))
    put(store, monkeypatch, 2, "cases-100.json", [case("c")], full(2))

    result = table_cases(store)

    assert not store.manifest(SOURCE)[2]["stored"]
    assert sorted(row["case_id"] for row in result.rows) == ["a", "c"]


def test_id_on_two_pages_takes_the_row_of_the_newer_page(store, monkeypatch):
    put(
        store,
        monkeypatch,
        1,
        "cases-100.json",
        [case("x", title="old")],
        full(1, False),
    )
    put(store, monkeypatch, 1, "cases-0.json", [case("y")], full(1))
    put(store, monkeypatch, 2, "cases-0.json", [case("x", title="new")])

    assert titles(store) == {"x": "new", "y": "t"}


def test_newer_incomplete_full_read_removes_no_case(store, monkeypatch):
    put(store, monkeypatch, 1, "cases-0.json", [case("a"), case("b")], full(1))
    put(store, monkeypatch, 2, "cases-0.json", [case("a")], full(2, end=False))

    assert set(titles(store)) == {"a", "b"}


def test_without_a_complete_full_read_every_stored_version_counts_newest_per_id(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("a"), case("b", title="old")])
    put(store, monkeypatch, 2, "cases-0.json", [case("b", title="new"), case("c")])
    put(store, monkeypatch, 3, "cases-0.json", [case("d")], full(3, end=False))

    assert titles(store) == {"a": "t", "b": "new", "c": "t", "d": "t"}


def test_case_before_2022_has_no_row_and_the_first_day_of_2022_has_one(
    store, monkeypatch
):
    old = case("old", FIRST_2022 - 1)
    put(store, monkeypatch, 1, "cases-0.json", [old, case("first", FIRST_2022)])

    assert set(titles(store)) == {"first"}


def test_pages_come_with_their_manifest_lines_and_days_and_empty_store_gives_nothing(
    store, monkeypatch
):
    assert table_cases(store).rows == []
    assert table_cases(store).pages == []
    put(store, monkeypatch, 2, "cases-0.json", [case("a"), case("b", JUNE_2)])
    put(store, monkeypatch, 1, "cases-100.json", [case("c")])

    pages = table_cases(store).pages

    assert [page.line["name"] for page in pages] == ["cases-100.json", "cases-0.json"]
    assert [page.line["fetched_at"][11:13] for page in pages] == ["01", "02"]
    assert [sorted(page.days) for page in pages] == [
        ["2026-06-01"],
        ["2026-06-01", "2026-06-02"],
    ]
