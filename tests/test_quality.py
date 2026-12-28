import dataclasses
import io
import json

import pandas as pd
import pytest
from conftest import EVENT_SOURCES, FIXTURES, OPEN_SOURCES, recorded_payloads
from euvsdisinfo_helpers import put_cases
from second_context import put_month, register_second
from stanford_helpers import DAY, FIXTURE, seed

from tracker import clock, records, sources
from tracker.errors import UserError
from tracker.layout import ALERTS_NAME, QUALITY_PATH, clean_path
from tracker.pipeline import ingest, quality
from tracker.schema import read_csv
from tracker.sources import euvsdisinfo, stanford
from tracker.store import LocalBackend, Payload, Store
from tracker.summary import SUMMARY_VAR

pytestmark = pytest.mark.disable_socket

START = "2026-03-05 10:00:00"


def set_clock(monkeypatch, stamp: str) -> None:
    now = pd.Timestamp(stamp, tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


def days_after(days: float) -> str:
    return str(pd.Timestamp(START) + pd.Timedelta(days=days))


def put_clean(store: Store, name: str, events: pd.DataFrame) -> None:
    table = io.BytesIO()
    events.to_parquet(table, index=False)
    store.backend.commit({clean_path(name): table.getvalue()}, "test")


def fetch(store: Store, name: str, status: int = 200) -> None:
    store.save(Payload(name, "file.csv", b"a,b\n1,2\n", "https://example.org", status))


def fixture_events(name: str) -> pd.DataFrame:
    return read_csv(FIXTURES / "events" / f"{name}.csv")


def put_context(store: Store) -> None:
    """Store a day of each context source and its month file, as a run does."""
    seed(store, {DAY: FIXTURE})
    stanford.write_months(store, {stanford.month_of(DAY)})
    put_cases(store)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch, tmp_path):
    set_clock(monkeypatch, START)
    monkeypatch.delenv(SUMMARY_VAR, raising=False)


@pytest.fixture
def store(tmp_path) -> Store:
    store = Store(LocalBackend(tmp_path / "store"))
    for name in EVENT_SOURCES:
        put_clean(store, name, fixture_events(name))
        fetch(store, name)
    put_context(store)
    return store


@pytest.fixture
def out(tmp_path):
    return tmp_path / "out"


def none_events() -> int:
    """The rows of the samples of every event source with attribution none."""
    return sum(
        int((fixture_events(name)["attribution"] == "none").sum())
        for name in EVENT_SOURCES
    )


def master(store: Store) -> pd.DataFrame:
    table = quality.read_table(store, QUALITY_PATH)
    assert table is not None
    return table


def test_two_runs_give_one_row_per_source_for_each_run(store, out, monkeypatch):
    quality.run(store, out)
    set_clock(monkeypatch, days_after(1))
    quality.run(store, out)

    for table, expected in [
        (master(store), sources.SOURCES),
        (pd.read_parquet(out / "nc" / "quality.parquet"), sources.SOURCES),
        (
            pd.read_parquet(out / "open" / "quality.parquet"),
            [*OPEN_SOURCES, euvsdisinfo.SOURCE],
        ),
    ]:
        counts = table.groupby("run_at")["source"].apply(sorted)
        assert len(counts) == 2
        assert all(names == sorted(expected) for names in counts)
    assert list(master(store).columns) == quality.COLUMNS


def test_first_run_adds_every_row_and_removes_none(store, out):
    quality.run(store, out)

    table = master(store)
    events = table[table["source"].isin(EVENT_SOURCES)]

    assert (events["rows_removed"] == 0).all()
    assert (events["rows_added"] == events["rows"]).all()
    assert events.set_index("source")["rows"].to_dict() == {
        "eodi": 10,
        "leiden": 8,
        "eurepoc": 6,
        "cedb": 3,
    }


def test_rows_added_and_removed_count_event_ids(store, out, monkeypatch):
    quality.run(store, out)
    events = fixture_events("eodi")
    added = events.head(1).copy()
    added["event_id"] = "eodi:NEW"
    put_clean(store, "eodi", pd.concat([events.iloc[2:], added], ignore_index=True))
    set_clock(monkeypatch, days_after(1))
    second = quality.run(store, out).set_index("source")

    assert second.loc["eodi", "rows"] == 9
    assert second.loc["eodi", "rows_added"] == 1
    assert second.loc["eodi", "rows_removed"] == 2
    assert second.loc["leiden", "rows_added"] == 0
    assert second.loc["leiden", "rows_removed"] == 0


def test_trend_survives_a_missing_build_folder(store, out, tmp_path, monkeypatch):
    quality.run(store, out)
    set_clock(monkeypatch, days_after(1))
    quality.run(store, tmp_path / "other")

    assert master(store)["run_at"].nunique() == 2
    assert (
        pd.read_parquet(tmp_path / "other" / "open" / "quality.parquet")[
            "run_at"
        ].nunique()
        == 2
    )


def test_open_family_file_holds_only_open_sources(store, out, monkeypatch):
    nc = fixture_events("eodi").head(2).copy()
    nc["source"] = "fakenc"
    nc["event_id"] = ["fakenc:1", "fakenc:2"]
    source = dataclasses.replace(sources.SOURCES["eodi"], family="nc")
    monkeypatch.setitem(sources.SOURCES, "fakenc", source)
    put_clean(store, "fakenc", nc)
    fetch(store, "fakenc")
    quality.run(store, out)

    assert "fakenc" not in set(
        pd.read_parquet(out / "open" / "quality.parquet")["source"]
    )
    assert "fakenc" in set(pd.read_parquet(out / "nc" / "quality.parquet")["source"])


def test_none_attribution_with_empty_actors_does_not_raise_the_share(store, out):
    current = quality.run(store, out).set_index("source")

    eodi = fixture_events("eodi")
    assert (eodi["attribution"] == "none").sum() == 9
    assert eodi["actors"].isna().sum() == 9
    assert current.loc["eodi", "empty_actors"] == 0.0


def test_empty_actors_of_an_attributed_row_raises_the_share(store, out):
    events = fixture_events("eodi")
    events.loc[events["attribution"] == "official", "actors"] = None
    put_clean(store, "eodi", events)
    current = quality.run(store, out).set_index("source")

    assert current.loc["eodi", "empty_actors"] == 1.0


def test_empty_share_counts_coordinates(store, out):
    current = quality.run(store, out).set_index("source")

    assert current.loc["eodi", "empty_lat"] == pytest.approx(0.2)
    assert current.loc["leiden", "empty_lon"] == 1.0
    assert current.loc["eodi", "empty_event_id"] == 0.0


def test_the_eodi_row_gives_the_newest_date_of_its_sample(store, out):
    current = quality.run(store, out).set_index("source")

    assert current.loc["eodi", "latest_event_date"] == "2026-09-26"


def test_summary_gives_none_events_and_new_none_events(
    store, out, tmp_path, monkeypatch
):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(SUMMARY_VAR, str(summary))
    quality.run(store, out)
    first = summary.read_text()
    assert "| source |" in first
    assert (
        f"Events with attribution none: {none_events()} ({none_events()} new in this run)."
        in first
    )

    new = fixture_events("eodi").head(1).copy()
    new["event_id"] = "eodi:NEW"
    new["attribution"] = "none"
    put_clean(
        store, "eodi", pd.concat([fixture_events("eodi"), new], ignore_index=True)
    )
    set_clock(monkeypatch, days_after(1))
    quality.run(store, out)

    assert (
        f"Events with attribution none: {none_events() + 1} (1 new in this run)."
        in (summary.read_text()[len(first) :])
    )


def test_summary_is_logged_without_a_summary_file(store, out, caplog):
    caplog.set_level("INFO")
    quality.run(store, out)

    assert f"Events with attribution none: {none_events()}" in caplog.text


def read_alert_file(out) -> dict[str, dict]:
    return json.loads((out / ALERTS_NAME).read_text(encoding="utf-8"))


def read_alerts(out) -> dict[str, list[str]]:
    """The causes of each source that has one, as the issues and the summary list."""
    return {
        name: [item["cause"] for item in entry["causes"]]
        for name, entry in read_alert_file(out).items()
        if entry["causes"]
    }


def test_a_run_with_no_problem_writes_empty_alerts_and_blank_causes(store, out):
    current = quality.run(store, out)

    assert read_alert_file(out) == {}
    assert current["cause"].isna().all()


def test_live_source_with_no_row_is_reported_and_the_run_passes(store, out):
    empty = fixture_events("eodi").iloc[0:0]
    put_clean(store, "eodi", empty)

    current = quality.run(store, out).set_index("source")

    assert read_alerts(out) == {"eodi": ["no row in the clean table"]}
    assert current.loc["eodi", "cause"] == "no row in the clean table"
    assert (out / "open" / "quality.parquet").exists()
    assert master(store).set_index("source").loc["eodi", "rows"] == 0


def test_a_source_with_no_clean_table_keeps_a_row_with_its_cause(
    store, out, tmp_path, monkeypatch
):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(SUMMARY_VAR, str(summary))
    (tmp_path / "store" / clean_path("eodi")).unlink()

    current = quality.run(store, out).set_index("source")

    assert read_alerts(out) == {"eodi": ["no clean table"]}
    assert current.loc["eodi", "cause"] == "no clean table"
    assert current.loc["eodi", "rows"] == 0
    assert current.loc["leiden", "rows"] > 0
    assert pd.isna(current.loc["leiden", "cause"])
    published = pd.read_parquet(out / "open" / "quality.parquet")
    assert set(published["source"]) == {*OPEN_SOURCES, euvsdisinfo.SOURCE}
    assert "`eodi`: no clean table" in summary.read_text()


def test_a_source_that_is_back_has_no_cause_at_the_next_run(
    store, out, tmp_path, monkeypatch
):
    (tmp_path / "store" / clean_path("eodi")).unlink()
    quality.run(store, out)

    set_clock(monkeypatch, days_after(1))
    put_clean(store, "eodi", fixture_events("eodi"))
    current = quality.run(store, out).set_index("source")

    assert read_alert_file(out) == {}
    assert pd.isna(current.loc["eodi", "cause"])
    assert current.loc["eodi", "rows_added"] == len(fixture_events("eodi"))


def test_live_source_fetched_four_days_ago_is_reported_and_static_is_not(
    tmp_path, out, monkeypatch
):
    store = Store(LocalBackend(tmp_path / "store"))
    for name in EVENT_SOURCES:
        put_clean(store, name, fixture_events(name))
    fetch(store, "eodi")
    fetch(store, "leiden")
    put_context(store)
    set_clock(monkeypatch, days_after(4))
    fetch(store, "cedb")
    current = quality.run(store, out)

    alerts = read_alerts(out)
    assert list(alerts) == ["eodi", "euvsdisinfo", "stanford"]
    assert alerts["eodi"][0].startswith("no successful fetch since")
    assert master(store)["run_at"].nunique() == 1
    assert len(current) == len(sources.SOURCES)
    assert (out / "open" / "quality.parquet").exists()

    fetch(store, "eodi")
    put_context(store)
    quality.run(store, out)
    assert read_alert_file(out) == {}


def test_live_source_fetched_three_days_ago_passes(store, out, monkeypatch):
    set_clock(monkeypatch, days_after(3))
    quality.run(store, out)
    assert read_alerts(out) == {}


def test_identical_payload_checked_again_counts_as_a_fetch(store, out, monkeypatch):
    set_clock(monkeypatch, days_after(2))
    (line,) = [store.save(Payload("eodi", "file.csv", b"a,b\n1,2\n", "u", 200))]
    assert line["stored"] is False
    set_clock(monkeypatch, days_after(4))
    current = quality.run(store, out).set_index("source")

    assert (
        current.loc["eodi", "last_fetch_at"]
        == pd.Timestamp(days_after(2), tz="UTC").isoformat()
    )


def test_live_source_without_a_successful_fetch_is_reported(tmp_path, out, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(SUMMARY_VAR, str(summary))
    store = Store(LocalBackend(tmp_path / "store"))
    for name in EVENT_SOURCES:
        put_clean(store, name, fixture_events(name))
    fetch(store, "eodi", status=503)
    fetch(store, "cedb")
    put_context(store)

    quality.run(store, out)

    assert read_alerts(out) == {"eodi": ["no successful fetch"]}
    assert "`eodi`: no successful fetch" in summary.read_text()


def test_a_refresh_that_failed_after_a_download_is_reported_until_it_succeeds(
    store, out, monkeypatch
):
    records.write_failure("eodi", "ValueError: Unknown category 'balloon'", store)
    first = quality.run(store, out).set_index("source")

    assert read_alerts(out) == {
        "eodi": ["refresh failed: ValueError: Unknown category 'balloon'"]
    }
    assert first.loc["eodi", "cause"] == (
        "refresh failed: ValueError: Unknown category 'balloon'"
    )

    records.write_failure("eodi", None, store)
    set_clock(monkeypatch, days_after(1))
    second = quality.run(store, out).set_index("source")

    assert read_alert_file(out) == {}
    assert pd.isna(second.loc["eodi", "cause"])


def test_the_causes_of_one_source_are_joined_in_its_row(store, out, tmp_path):
    (tmp_path / "store" / clean_path("eodi")).unlink()
    records.write_failure("eodi", "ValueError: bad file", store)

    current = quality.run(store, out).set_index("source")

    assert (
        current.loc["eodi", "cause"]
        == "no clean table; refresh failed: ValueError: bad file"
    )
    assert read_alerts(out)["eodi"] == [
        "no clean table",
        "refresh failed: ValueError: bad file",
    ]


def test_the_run_fails_and_writes_nothing_when_no_source_has_a_clean_table(
    tmp_path, out
):
    store = Store(LocalBackend(tmp_path / "store"))

    with pytest.raises(ValueError, match="no source has a clean table"):
        quality.run(store, out)
    assert not out.exists()
    assert quality.read_table(store, QUALITY_PATH) is None


T1, T2, T3 = (pd.Timestamp(days_after(d), tz="UTC").isoformat() for d in (0, 1, 2))


def serve_files(monkeypatch, name: str, files: dict[str, bytes], **changes) -> None:
    """Make source `name` download `files`, with the given steps replaced."""
    adapter = sources.SOURCES[name].adapter
    monkeypatch.setattr(
        adapter,
        "extract",
        lambda: [
            Payload(name, file, content, f"https://e/{file}", 200)
            for file, content in files.items()
        ],
    )
    for step, replacement in changes.items():
        monkeypatch.setattr(adapter, step, replacement)


def ingest_at(monkeypatch, store: Store, name: str, day: int, files, **changes):
    set_clock(monkeypatch, days_after(day))
    if "all.bin" in files:
        changes.setdefault("normalize", fixture_normalize())
        changes.setdefault("updated_by_source", lambda files: None)
    serve_files(monkeypatch, name, files, **changes)
    ingest.ingest(name, store)


def quality_row(store: Store, out, name: str) -> pd.Series:
    return quality.run(store, out).set_index("source").loc[name]


def fixture_normalize():
    """A `normalize` that maps `good` and rejects the other contents."""
    events = fixture_events("eodi")
    invalid = events.copy()
    invalid["date_precision"] = "never"
    results = {b"good": events, b"short": events.head(1), b"invalid": invalid}

    def normalize(files):
        content = files["all.bin"]
        if content == b"malformed":
            raise ValueError("malformed file")
        return results[content]

    return normalize


@pytest.fixture
def ingested(tmp_path, monkeypatch) -> Store:
    """A store where each source was ingested from its recorded files at T1."""
    store = Store(LocalBackend(tmp_path / "ingested"))
    ingest_at(monkeypatch, store, "leiden", 0, recorded_payloads("leiden"))
    ingest_at(monkeypatch, store, "eodi", 0, recorded_payloads("eodi"))
    return store


@pytest.mark.parametrize(
    ("rejected", "error", "message"),
    [
        (b"malformed", ValueError, "malformed file"),
        (b"invalid", UserError, "Unknown date_precision values"),
        (b"short", UserError, "eodi: 1 events, 10 before"),
    ],
)
def test_a_rejected_download_does_not_move_downloaded_at(
    store, out, monkeypatch, rejected, error, message
):
    good = {"all.bin": b"good"}
    ingest_at(monkeypatch, store, "eodi", 0, good, normalize=fixture_normalize())
    with pytest.raises(error, match=message):
        ingest_at(
            monkeypatch,
            store,
            "eodi",
            1,
            {"all.bin": rejected},
            normalize=fixture_normalize(),
        )
    set_clock(monkeypatch, days_after(2))
    row = quality_row(store, out, "eodi")

    assert row["downloaded_at"] == T1
    assert row["last_fetch_at"] == T2


def test_an_accepted_download_with_the_same_file_moves_downloaded_at(
    store, out, monkeypatch
):
    for day in (0, 2):
        ingest_at(
            monkeypatch,
            store,
            "eodi",
            day,
            {"all.bin": b"good"},
            normalize=fixture_normalize(),
        )
    row = quality_row(store, out, "eodi")

    assert row["downloaded_at"] == T3
    assert [line["stored"] for line in store.manifest("eodi")][-2:] == [True, False]


def test_a_rebuild_with_no_network_gives_the_same_two_dates(ingested, out, monkeypatch):
    before = quality.run(ingested, out).set_index("source")

    set_clock(monkeypatch, days_after(2))
    ingest.rebuild(None, ingested)
    after = quality.run(ingested, out).set_index("source")

    for name in ("eodi", "leiden"):
        assert before.loc[name, "downloaded_at"] == after.loc[name, "downloaded_at"]
        assert (
            before.loc[name, "updated_by_source"]
            == after.loc[name, "updated_by_source"]
        )
    assert after.loc["leiden", "downloaded_at"] == T1
    assert after.loc["leiden", "updated_by_source"] == "2026-01-13T14:22:43Z"


def test_the_rows_of_eodi_and_leiden_give_the_date_of_the_last_change(ingested, out):
    current = quality.run(ingested, out).set_index("source")

    assert current.loc["leiden", "updated_by_source"] == "2026-01-13T14:22:43Z"
    assert current.loc["eodi", "updated_by_source"] == "2026-11-12T14:17:00Z"


def test_a_source_that_gives_no_date_has_a_blank_updated_by_source(
    store, out, monkeypatch
):
    ingest_at(
        monkeypatch,
        store,
        "eodi",
        0,
        {"all.bin": b"good"},
        normalize=fixture_normalize(),
        updated_by_source=lambda files: None,
    )
    row = quality_row(store, out, "eodi")

    assert row["updated_by_source"] is None
    assert row["downloaded_at"] == T1


def test_a_clean_table_with_no_lineage_gives_blank_dates(store, out):
    assert records.read_lineage("eodi", store) is None
    row = quality_row(store, out, "eodi")

    assert row["downloaded_at"] is None
    assert row["updated_by_source"] is None


def test_the_rows_of_an_older_history_get_blank_values_in_the_new_columns(
    store, out, monkeypatch
):
    quality.run(store, out)
    new = ["downloaded_at", "updated_by_source"]
    old = master(store).drop(columns=new)
    store.backend.commit({QUALITY_PATH: quality.to_parquet(old)}, "test")
    ingest_at(
        monkeypatch,
        store,
        "eodi",
        1,
        {"all.bin": b"good"},
        normalize=fixture_normalize(),
    )
    quality.run(store, out)
    table = master(store)

    assert list(table.columns) == quality.COLUMNS
    older = table[table["run_at"] == pd.Timestamp(START, tz="UTC").isoformat()]
    assert len(older) == len(sources.SOURCES)
    assert older[new].isna().all().all()
    newest = table[table["run_at"] == table["run_at"].max()].set_index("source")
    assert newest.loc["eodi", "downloaded_at"] == T2


def test_a_second_context_source_has_a_quality_row_with_its_own_days_and_stale_alert(
    store, out, monkeypatch
):
    adapter = register_second(monkeypatch)
    put_month(store, adapter, [1, 2])

    quality.run(store, out)

    row = master(store).set_index("source").loc[adapter.key]
    assert row["rows"] == 2
    assert row["latest_event_date"] == "2026-10-31"
    stanford_row = master(store).set_index("source").loc[stanford.SOURCE]
    assert stanford_row["latest_event_date"] == str(DAY)
    assert pd.isna(stanford_row["cause"])
    assert row["cause"].endswith(
        "no new day stored since 2026-02-20T05:00:00+00:00 (more than 7 days)"
    )


def test_a_context_source_adds_the_causes_that_its_adapter_checks_itself(
    store, out, monkeypatch
):
    adapter = register_second(monkeypatch, extra=["its own check found a fault"])
    put_month(store, adapter, [1, 2])

    quality.run(store, out)

    row = master(store).set_index("source").loc[adapter.key]
    assert row["cause"].endswith("; its own check found a fault")
    assert "its own check" not in str(
        master(store).set_index("source").loc["stanford", "cause"]
    )


def test_a_fault_of_the_own_check_of_a_context_source_gives_one_cause_and_keeps_the_others(
    store, out, monkeypatch
):
    adapter = register_second(monkeypatch)
    put_month(store, adapter, [1, 2])

    def fail(store):
        raise TypeError("a text column")

    monkeypatch.setattr(adapter, "extra_causes", fail)

    quality.run(store, out)

    row = master(store).set_index("source").loc[adapter.key]
    assert "no new day stored since" in row["cause"]
    assert row["cause"].endswith("; the source's own check failed: TypeError")


def test_an_event_row_and_a_context_row_give_the_same_shared_fields():
    fetched = pd.Timestamp("2026-03-05 09:00:00", tz="UTC")
    lineage = {"downloaded_at": "2026-03-05T08:00:00+00:00"}
    events = fixture_events("eodi")
    days = pd.DataFrame({"day": [1]})

    event_row = quality.source_row(
        "eodi", events, None, fetched, "run", lineage, ["a", "b"]
    )
    context_row = quality.context_row("eodi", days, fetched, "run", lineage, ["a", "b"])

    shared = {
        "run_at": "run",
        "source": "eodi",
        "last_fetch_at": "2026-03-05T09:00:00+00:00",
        "downloaded_at": "2026-03-05T08:00:00+00:00",
        "cause": "a; b",
    }
    assert {key: event_row[key] for key in shared} == shared
    assert {key: context_row[key] for key in shared} == shared


NOW = pd.Timestamp("2026-12-10 04:17:00", tz="UTC")


@pytest.mark.parametrize(
    ("source", "age", "expected"),
    [
        pytest.param("euvsdisinfo", pd.Timedelta(days=14), [], id="euvsdisinfo-at-14"),
        pytest.param(
            "euvsdisinfo",
            pd.Timedelta(days=14, seconds=1),
            ["no new day stored since 2026-11-26T04:16:59+00:00 (more than 14 days)"],
            id="euvsdisinfo-after-14",
        ),
        pytest.param(
            "euvsdisinfo", pd.Timedelta(days=8), [], id="euvsdisinfo-keeps-no-7-days"
        ),
        pytest.param(
            "stanford",
            pd.Timedelta(days=7, seconds=1),
            ["no new day stored since 2026-12-03T04:16:59+00:00 (more than 7 days)"],
            id="stanford-after-7",
        ),
    ],
)
def test_the_days_of_the_new_day_rule_come_from_each_context_source(
    source, age, expected
):
    events = pd.DataFrame({"day": [1]})

    found = quality.causes(source, events, NOW, None, NOW, NOW - age)

    assert found == expected


def raw_bytes(store: Store) -> dict[str, bytes]:
    root = store.backend.root
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def block_open_folder(folder):
    (folder / "open").write_text("a file")


def block_nc_folder(folder):
    (folder / "nc").write_text("a file")


def block_alerts_file(folder):
    (folder / ALERTS_NAME).mkdir()


def refuse_commit(store, monkeypatch):
    def refuse(files, message):
        raise OSError("commit refused")

    monkeypatch.setattr(store.backend, "commit", refuse)


@pytest.mark.parametrize(
    "block",
    [
        pytest.param(block_open_folder, id="first-local-write"),
        pytest.param(block_nc_folder, id="middle-local-write"),
        pytest.param(block_alerts_file, id="last-local-write"),
    ],
)
def test_a_failed_local_write_leaves_the_raw_store_and_summary_unchanged(
    store, out, tmp_path, monkeypatch, block
):
    quality.run(store, out)
    before = raw_bytes(store)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(SUMMARY_VAR, str(summary))
    set_clock(monkeypatch, days_after(1))
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    block(blocked)

    with pytest.raises(OSError):
        quality.run(store, blocked)

    assert raw_bytes(store) == before
    assert not summary.exists()


def test_a_failed_commit_writes_no_summary(store, out, tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(SUMMARY_VAR, str(summary))
    refuse_commit(store, monkeypatch)

    with pytest.raises(OSError, match="commit refused"):
        quality.run(store, out)

    assert not summary.exists()
    assert quality.read_table(store, QUALITY_PATH) is None
