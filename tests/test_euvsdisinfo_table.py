"""The choice of the cases of the EUvsDisinfo table from stored pages with fetch times."""

import pandas as pd
import pytest
from test_euvsdisinfo_head import body

from tracker import clock
from tracker.errors import UserError
from tracker.sources.euvsdisinfo import SOURCE, table_cases
from tracker.store import LocalBackend, Payload, Store, StoreError

FIRST_2022 = 1640995200
JUNE_1 = 1780272000
JUNE_2 = JUNE_1 + 86400


@pytest.fixture
def store(tmp_path):
    return Store(LocalBackend(tmp_path))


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


def test_newer_incomplete_full_read_removes_no_case_and_adds_its_edits_and_new_cases(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("a"), case("b")], full(1))
    page = [case("c"), case("a", title="edited")]
    put(store, monkeypatch, 2, "cases-0.json", page, full(2, end=False))

    assert titles(store) == {"a": "edited", "b": "t", "c": "t"}


def test_without_a_complete_full_read_every_stored_version_counts_newest_per_id(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("a"), case("b", title="old")])
    put(store, monkeypatch, 2, "cases-0.json", [case("b", title="new"), case("c")])
    put(store, monkeypatch, 3, "cases-0.json", [case("d")], full(3, end=False))

    assert titles(store) == {"a": "t", "b": "new", "c": "t", "d": "t"}


def test_newest_version_dated_before_2022_leaves_no_row_for_its_id(store, monkeypatch):
    put(store, monkeypatch, 1, "cases-0.json", [case("x", FIRST_2022), case("y")])
    put(store, monkeypatch, 2, "cases-0.json", [case("x", FIRST_2022 - 1)])

    assert set(titles(store)) == {"y"}


def test_older_version_that_the_mapping_refuses_raises_nothing_once_replaced(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("x", "not a date")])
    put(store, monkeypatch, 2, "cases-0.json", [case("x", title="fixed")])

    assert titles(store) == {"x": "fixed"}


def test_refused_newest_version_raises_a_user_error(store, monkeypatch):
    put(store, monkeypatch, 1, "cases-0.json", [case("x", "not a date")])

    with pytest.raises(UserError, match="not a Unix timestamp"):
        table_cases(store)


def test_equal_fetch_times_keep_manifest_order_across_a_head_line_and_a_full_line(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-100.json", [case("x", title="head"), case("h")])
    put(store, monkeypatch, 1, "cases-0.json", [case("x", title="full")], full(1))

    assert titles(store) == {"x": "full", "h": "t"}


def test_missing_payload_raises_a_store_error_before_any_row(tmp_path, monkeypatch):
    store = Store(LocalBackend(tmp_path))
    put(store, monkeypatch, 1, "cases-0.json", [case("a")])
    (tmp_path / store.manifest(SOURCE)[0]["path"]).unlink()

    with pytest.raises(StoreError, match="missing payload"):
        table_cases(store)


def test_empty_store_gives_no_row_and_no_page(store):
    assert table_cases(store) == ([], [])


def test_pages_come_with_their_manifest_lines_and_bytes_oldest_fetch_first(
    store, monkeypatch
):
    put(store, monkeypatch, 2, "cases-0.json", [case("a")])
    put(store, monkeypatch, 1, "cases-100.json", [case("c")])

    pages = table_cases(store).pages

    assert [page.line["name"] for page in pages] == ["cases-100.json", "cases-0.json"]
    assert [page.line["fetched_at"][11:13] for page in pages] == ["01", "02"]
    assert pages[1].content == body([case("a")])
