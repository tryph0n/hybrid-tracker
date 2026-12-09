"""The EUvsDisinfo context source: month files, lineage record, rebuild, newest day."""

import shutil
from datetime import date

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from test_euvsdisinfo_head import Fake, body
from test_euvsdisinfo_table import JUNE_1, JUNE_2, case, put

from tracker import clock, records
from tracker.errors import UserError
from tracker.layout import lineage_path
from tracker.sources import euvsdisinfo
from tracker.sources.euvsdisinfo import (
    EUvsDisinfo,
    ingest_cases,
    month_path,
    rebuild_months,
    table_cases,
)
from tracker.store import LocalBackend, Payload, Store

JULY_1 = JUNE_1 + 30 * 86400
JUNE_PATH = month_path("2026-06")
JULY_PATH = month_path("2026-07")


class RecordingBackend(LocalBackend):
    def __init__(self, root):
        super().__init__(root)
        self.commits = []
        self.reads = []
        self.fail_commit = None

    def read(self, path):
        self.reads.append(path)
        return super().read(path)

    def commit(self, files, message):
        if self.fail_commit is not None and len(self.commits) == self.fail_commit:
            raise OSError("commit failed")
        self.commits.append(set(files))
        super().commit(files, message)


@pytest.fixture
def store(tmp_path):
    return Store(RecordingBackend(tmp_path))


def at(monkeypatch, hour, day="2026-12-09"):
    now = pd.Timestamp(f"{day} {hour:02d}:00:00", tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


def run(store, monkeypatch, hour, cases, day="2026-12-09"):
    at(monkeypatch, hour, day)
    store.backend.commits.clear()
    ingest_cases(store, Fake(cases))


def month_rows(store, path):
    return pq.read_table(store.backend.root / path).to_pylist()


def test_month_files_hold_one_row_per_case_in_the_month_of_its_day_with_fixed_types(
    store, monkeypatch
):
    cases = [
        case("b", JUNE_2),
        case("c", JULY_1),
        case("a", JUNE_1),
        case("aa", JUNE_2),
    ]

    run(store, monkeypatch, 1, cases)

    june = month_rows(store, JUNE_PATH)
    assert [(row["case_id"], row["day"]) for row in june] == [
        ("a", date(2026, 6, 1)),
        ("aa", date(2026, 6, 2)),
        ("b", date(2026, 6, 2)),
    ]
    assert june[0] == {
        "case_id": "a",
        "day": date(2026, 6, 1),
        "countries_discussed": "",
        "title": "t",
        "url": "https://euvsdisinfo.eu/report/a",
    }
    assert [row["case_id"] for row in month_rows(store, JULY_PATH)] == ["c"]
    schema = pq.read_schema(store.backend.root / JUNE_PATH)
    assert schema.names == euvsdisinfo.COLUMNS
    assert schema.field("day").type == pa.date32()
    assert [
        schema.field(name).type for name in schema.names[:1] + schema.names[2:]
    ] == [pa.large_string()] * 4


def test_the_source_reads_its_month_files_for_the_build_and_the_quality_check(
    store, monkeypatch
):
    source = EUvsDisinfo()
    assert not source.has_table(store)
    assert source.table_days(store) is None

    run(store, monkeypatch, 1, [case("a", JUNE_1), case("c", JULY_1)])

    assert source.has_table(store)
    assert source.stored_months(store) == ["2026-06", "2026-07"]
    assert source.read_month(store, "2026-06") == store.backend.read(JUNE_PATH)
    assert source.read_month(store, "2025-01") is None
    assert list(source.table_days(store)["day"]) == [date(2026, 6, 1), date(2026, 7, 1)]
    assert source.stored_days(store) == [date(2026, 6, 1), date(2026, 7, 1)]


def test_a_second_run_with_one_case_changed_rewrites_only_the_month_of_that_case(
    store, monkeypatch
):
    run(store, monkeypatch, 1, [case("a", JUNE_1), case("c", JULY_1)])

    run(store, monkeypatch, 2, [case("a", JUNE_1), case("c", JULY_1, title="new")])

    written = {path for files in store.backend.commits for path in files}
    assert JULY_PATH in written
    assert JUNE_PATH not in written
    assert month_rows(store, JULY_PATH)[0]["title"] == "new"


def test_a_date_edit_that_empties_a_month_rewrites_both_months_and_keeps_the_types(
    store, monkeypatch
):
    run(store, monkeypatch, 1, [case("a", JUNE_1), case("c", JULY_1)])

    run(store, monkeypatch, 2, [case("a", JUNE_1), case("c", JUNE_2)])

    written = {path for files in store.backend.commits for path in files}
    assert {JUNE_PATH, JULY_PATH} <= written
    empty = pq.read_table(store.backend.root / JULY_PATH)
    assert empty.num_rows == 0
    assert empty.schema == euvsdisinfo.MONTH_SCHEMA
    assert len(month_rows(store, JUNE_PATH)) == 2


def test_pages_saved_by_a_run_that_stopped_before_the_write_get_their_month_files(
    store, monkeypatch
):
    cases = [case("a", JUNE_1), case("c", JULY_1)]
    put(store, monkeypatch, 1, "cases-0.json", cases)
    assert store.backend.read(JUNE_PATH) is None

    run(store, monkeypatch, 2, cases)

    assert [row["case_id"] for row in month_rows(store, JUNE_PATH)] == ["a"]
    assert [row["case_id"] for row in month_rows(store, JULY_PATH)] == ["c"]


def test_each_commit_with_month_files_holds_the_record_and_stays_under_the_file_limit(
    store, monkeypatch
):
    monkeypatch.setattr(euvsdisinfo, "MAX_FILES_PER_COMMIT", 3)
    days = [JUNE_1 + n * 31 * 86400 for n in range(5)]

    run(store, monkeypatch, 1, [case(f"c{n}", day) for n, day in enumerate(days)])

    commits = [
        files
        for files in store.backend.commits
        if any(path.startswith("clean/") for path in files)
    ]
    assert len(commits) == 3
    assert all(lineage_path("euvsdisinfo") in files for files in commits)
    assert all(len(files) <= 3 for files in commits)
    assert len({path for files in commits for path in files}) == 6


def test_a_run_with_pages_identical_to_the_stored_ones_writes_only_the_record(
    store, monkeypatch
):
    cases = [case("a", JUNE_1), case("old", JUNE_1 - 40 * 86400)]
    run(store, monkeypatch, 1, cases)
    first = records.read_lineage("euvsdisinfo", store)

    run(store, monkeypatch, 2, cases)

    assert [line["stored"] for line in store.manifest("euvsdisinfo")] == [True, False]
    assert store.backend.commits[-1] == {lineage_path("euvsdisinfo")}
    assert (
        sum(lineage_path("euvsdisinfo") in files for files in store.backend.commits)
        == 1
    )
    second = records.read_lineage("euvsdisinfo", store)
    assert first["downloaded_at"] == "2026-12-09T01:00:00+00:00"
    assert second["downloaded_at"] == "2026-12-09T02:00:00+00:00"
    assert [page["name"] for page in first["payloads"]] == ["cases-0.json"]


def test_a_rebuild_after_an_ingest_commits_nothing_also_with_a_code_commit_set(
    store, monkeypatch
):
    run(store, monkeypatch, 1, [case("a", JUNE_1)])
    store.backend.commits.clear()
    monkeypatch.setenv("GITHUB_SHA", "0123456789abcdef")

    assert rebuild_months(store) is True

    assert store.backend.commits == []


def test_a_failed_fetch_writes_nothing_to_the_clean_store(store, monkeypatch):
    run(store, monkeypatch, 1, [case("a", JUNE_1)])
    before = store.backend.read(JUNE_PATH)
    store.backend.commits.clear()

    def failing(limit, offset, *, context=None, deadline=euvsdisinfo.DEADLINE):
        raise OSError("the server is down")

    at(monkeypatch, 2)
    with pytest.raises(OSError, match="the server is down"):
        ingest_cases(store, failing)

    assert store.backend.commits == []
    assert store.backend.read(JUNE_PATH) == before


def test_a_run_stopped_between_two_commits_leaves_the_missing_month_files_to_the_next_run(
    store, monkeypatch
):
    monkeypatch.setattr(euvsdisinfo, "MAX_FILES_PER_COMMIT", 3)
    days = [JUNE_1 + n * 31 * 86400 for n in range(5)]
    cases = [case(f"c{n}", day) for n, day in enumerate(days)]
    at(monkeypatch, 1)
    store.backend.fail_commit = 3
    with pytest.raises(OSError, match="commit failed"):
        ingest_cases(store, Fake(cases))
    store.backend.fail_commit = None

    run(store, monkeypatch, 2, cases)

    months = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    assert euvsdisinfo.stored_months(store) == months


def test_the_record_lists_the_newest_version_of_each_page_that_the_table_reads(
    store, monkeypatch
):
    run(store, monkeypatch, 1, [case("a", JUNE_1)])
    run(store, monkeypatch, 2, [case("a", JUNE_1, title="new")])

    record = records.read_lineage("euvsdisinfo", store)

    newest = [
        line for line in store.payloads("euvsdisinfo") if line["name"] == "cases-0.json"
    ][-1]
    assert [page for page in record["payloads"] if page["name"] == "cases-0.json"] == [
        {"name": "cases-0.json", "path": newest["path"], "sha256": newest["sha256"]}
    ]
    assert store.backend.read(newest["path"]).count(b"new") == 1


def test_a_rebuild_with_no_stored_page_returns_false_and_writes_nothing(
    store, tmp_path
):
    assert rebuild_months(store) is False
    assert EUvsDisinfo().rebuild(store) is False

    assert list(tmp_path.rglob("*")) == []
    assert store.backend.commits == []


def test_a_rebuild_with_stored_pages_writes_the_files_of_the_ingest_with_no_request(
    store, monkeypatch, tmp_path
):
    run(store, monkeypatch, 1, [case("a", JUNE_1), case("c", JULY_1)])
    written = {
        path.relative_to(tmp_path).as_posix(): path.read_bytes()
        for path in (tmp_path / "clean").rglob("*")
        if path.is_file()
    }
    shutil.rmtree(tmp_path / "clean")

    assert EUvsDisinfo().rebuild(store) is True

    rebuilt = {
        path.relative_to(tmp_path).as_posix(): path.read_bytes()
        for path in (tmp_path / "clean").rglob("*")
        if path.is_file()
    }
    assert rebuilt == written
    assert len(rebuilt) == 3


def stored_at(hour, day="2026-12-09"):
    return pd.Timestamp(f"{day} {hour:02d}:00:00", tz="UTC")


def test_the_ingest_of_the_class_reads_with_the_client_of_the_module(
    store, monkeypatch
):
    monkeypatch.setattr(euvsdisinfo, "call_cases", Fake([case("a", JUNE_1)]))
    at(monkeypatch, 1)

    EUvsDisinfo().ingest(store)

    assert [row["case_id"] for row in month_rows(store, JUNE_PATH)] == ["a"]


def test_the_newest_day_is_stored_at_the_first_save_that_held_a_case_of_that_day(
    store, monkeypatch
):
    source = EUvsDisinfo()
    assert source.new_day_stored_at(store) is None

    run(store, monkeypatch, 1, [case("a", JUNE_1)])
    assert source.new_day_stored_at(store) == stored_at(1)

    run(store, monkeypatch, 2, [case("b", JUNE_2), case("a", JUNE_1)])
    assert source.new_day_stored_at(store) == stored_at(2)

    run(store, monkeypatch, 3, [case("b", JUNE_2, title="edit"), case("d", JUNE_1)])
    assert source.new_day_stored_at(store) == stored_at(2)


def test_a_later_full_read_with_identical_pages_keeps_the_time_of_the_newest_day(
    store, monkeypatch
):
    cases = [case("a", JUNE_1)]
    run(store, monkeypatch, 1, cases)

    run(store, monkeypatch, 1, cases, day="2026-12-17")

    assert [line["stored"] for line in store.manifest("euvsdisinfo")] == [True, False]
    assert EUvsDisinfo().new_day_stored_at(store) == stored_at(1)


def test_saves_fetched_before_the_newest_day_are_not_read(store, monkeypatch):
    run(store, monkeypatch, 1, [case("a", JUNE_1)], day="2026-06-01")
    early = store.payloads("euvsdisinfo")[0]["path"]
    run(store, monkeypatch, 1, [case("b", JUNE_2)], day="2026-06-02")
    store.backend.reads.clear()

    found = EUvsDisinfo().new_day_stored_at(store)

    assert found == stored_at(1, "2026-06-02")
    assert early not in store.backend.reads


def test_a_case_dated_after_its_save_is_found_by_the_scan_of_every_version(
    store, monkeypatch
):
    at(monkeypatch, 1, "2026-06-01")
    page = body([case("a", JUNE_1), case("b", JUNE_2)])
    store.save(
        Payload("euvsdisinfo", "cases-0.json", page, "cases?limit=100&offset=0", 200)
    )
    at(monkeypatch, 5)
    euvsdisinfo.write_months(store)

    assert EUvsDisinfo().new_day_stored_at(store) == stored_at(1, "2026-06-01")


def test_a_case_that_the_mapping_refuses_does_not_stop_the_days_or_the_newest_day(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("a", JUNE_1)])
    euvsdisinfo.write_months(store)
    atlantis = {**case("z", JUNE_2), "countries": [{"title": "Atlantis"}]}
    put(store, monkeypatch, 2, "cases-100.json", [atlantis])
    with pytest.raises(UserError, match="Atlantis"):
        table_cases(store)

    source = EUvsDisinfo()

    assert source.stored_days(store) == [date(2026, 6, 1)]
    assert source.new_day_stored_at(store) == stored_at(1)


def test_a_case_whose_date_is_refused_does_not_stop_the_time_of_the_newest_day(
    store, monkeypatch
):
    put(store, monkeypatch, 1, "cases-0.json", [case("x", "not a date")])
    put(store, monkeypatch, 2, "cases-0.json", [case("x", JUNE_1)])
    euvsdisinfo.write_months(store)

    assert EUvsDisinfo().new_day_stored_at(store) == stored_at(2)
