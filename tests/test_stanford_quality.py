"""The quality row and the stale alert of the Stanford context source."""

from datetime import timedelta

import pandas as pd
import pytest
from stanford_helpers import (
    DAYS,
    FIXTURE,
    LAST,
    START,
    bad,
    changed,
    quality_rows,
    read_alerts,
    run_day,
    seed,
    set_clock,
    stanford_store,
)
from test_alerts import FakeGh
from test_stanford_regime import put_months

from tracker import cli, clock, records
from tracker.layout import (
    ALERTS_NAME,
    EVENT_IDS_PATH,
    QUALITY_PATH,
    lineage_path,
    month_path,
)
from tracker.pipeline import alerts, quality
from tracker.sources import stanford

pytestmark = pytest.mark.disable_socket

RUN = "https://example.org/run/1"


@pytest.fixture
def store(tmp_path, monkeypatch):
    return stanford_store(tmp_path, monkeypatch)


def alert_actions(store, gh) -> list[str]:
    path = store.backend.root.parent / "out" / ALERTS_NAME
    done = alerts.sync(path, RUN, gh)
    return [action.kind for action in done if action.source == stanford.SOURCE]


def test_a_404_for_a_day_not_published_is_a_successful_fetch(store, monkeypatch):
    lines = run_day(store, monkeypatch, 1, DAYS)

    assert {line["status"] for line in lines} == {200}
    fetched = quality.last_fetch(store, stanford.SOURCE)
    assert fetched == START + pd.Timedelta(days=1)
    now = clock.utc_now()
    assert (
        quality.causes(stanford.SOURCE, pd.DataFrame({"day": [1]}), fetched, None, now)
        == []
    )
    assert stanford.SOURCE not in read_alerts(store)


def test_the_quality_row_gives_the_newest_stored_day_and_a_blank_update_date(
    store, monkeypatch
):
    run_day(store, monkeypatch, 1, DAYS)
    row = quality.read_table(store, QUALITY_PATH).set_index("source")
    row = row.loc[stanford.SOURCE]

    assert row["rows"] == 40
    assert row["latest_event_date"] == "2026-11-22"
    assert pd.isna(row["updated_by_source"])
    assert row["downloaded_at"] == (START + pd.Timedelta(days=1)).isoformat()
    assert pd.isna(row["cause"])
    assert (row[quality.COUNT_COLUMNS[1:]] == 0).all()
    assert row[quality.EMPTY_COLUMNS].isna().all()
    ids = quality.read_table(store, EVENT_IDS_PATH)
    assert stanford.SOURCE not in set(ids["source"])
    assert stanford.SOURCE not in read_alerts(store)


def test_the_alert_opens_after_seven_days_with_no_new_day_and_closes_on_a_new_one(
    store, monkeypatch
):
    gh = FakeGh()
    lines = run_day(store, monkeypatch, 7, DAYS)
    assert len(lines) == stanford.RECHECK_DAYS
    assert stanford.SOURCE not in read_alerts(store)
    assert alert_actions(store, gh) == []

    run_day(store, monkeypatch, 8, DAYS)
    found = read_alerts(store)[stanford.SOURCE]
    assert len(found) == 1
    assert found[0].startswith("no new day stored since 2026-11-24T04:17:00+00:00")
    assert alert_actions(store, gh) == ["open"]

    run_day(store, monkeypatch, 9, DAYS)
    assert stanford.SOURCE in read_alerts(store)
    assert alert_actions(store, gh) == ["comment"]
    assert "Source alert: stanford" in gh.open_titles()

    run_day(store, monkeypatch, 10, [*DAYS, LAST + timedelta(days=1)])
    assert stanford.SOURCE not in read_alerts(store)
    assert alert_actions(store, gh) == ["close"]
    assert "Source alert: stanford" not in gh.open_titles()


def test_a_download_that_the_mapping_refuses_moves_last_fetch_and_not_downloaded(
    store, monkeypatch
):
    run_day(store, monkeypatch, 1, DAYS)
    month = store.backend.root / month_path(stanford.SOURCE, stanford.month_of(LAST))
    before = month.read_bytes()
    files = {day: FIXTURE for day in DAYS} | {LAST: bad(FIXTURE)}
    run_day(store, monkeypatch, 2, files, refused=True)
    rows = quality_rows(store)

    one, two = (START + pd.Timedelta(days=n) for n in (1, 2))
    assert list(rows["downloaded_at"]) == [one.isoformat()] * 2
    assert list(rows["last_fetch_at"]) == [one.isoformat(), two.isoformat()]
    assert month.read_bytes() == before


def test_an_accepted_download_of_the_same_files_moves_downloaded_and_not_the_newest_day(
    store, monkeypatch
):
    run_day(store, monkeypatch, 1, DAYS)
    month = store.backend.root / month_path(stanford.SOURCE, stanford.month_of(LAST))
    before = month.read_bytes()
    run_day(store, monkeypatch, 2, DAYS)
    rows = quality_rows(store)

    assert list(rows["downloaded_at"]) == [
        (START + pd.Timedelta(days=n)).isoformat() for n in (1, 2)
    ]
    assert list(rows["latest_event_date"]) == ["2026-11-22"] * 2
    assert month.read_bytes() == before


def test_the_record_and_the_changed_month_files_go_in_one_commit(store):
    seed(store, {LAST: changed(4)})
    store.backend.commits.clear()
    commits = store.backend.commits
    written = stanford.write_months(store, {stanford.month_of(LAST)})

    assert written == [month_path(stanford.SOURCE, stanford.month_of(LAST))]
    assert [set(files) for files in commits] == [
        {*written, lineage_path(stanford.SOURCE)}
    ]


def test_downloaded_is_blank_when_the_source_has_no_record(store):
    (store.backend.root / lineage_path(stanford.SOURCE)).unlink()
    cli.main(["quality", "--out", str(store.backend.root.parent / "out")])
    rows = quality_rows(store)

    assert records.read_lineage(stanford.SOURCE, store) is None
    assert rows["downloaded_at"].isna().all()
    assert list(rows["latest_event_date"]) == ["2026-11-22"]


def test_a_changed_file_of_a_day_already_held_does_not_reset_the_seven_day_clock(
    store, monkeypatch
):
    run_day(store, monkeypatch, 8, {day: FIXTURE for day in DAYS} | {LAST: changed(4)})

    assert stanford.new_day_stored_at(store) == START
    assert len(read_alerts(store)[stanford.SOURCE]) == 1  # the change day alone


def test_a_run_where_every_day_answers_404_is_not_a_fetch_and_the_server_down_gives_both_causes(
    store, monkeypatch
):
    lines = run_day(store, monkeypatch, 4, [])
    assert lines == []
    assert quality.last_fetch(store, stanford.SOURCE) == START
    (found,) = read_alerts(store)[stanford.SOURCE]
    assert found.startswith("no successful fetch since 2026-11-24T04:17:00+00:00")

    run_day(store, monkeypatch, 8, [])
    first, second = read_alerts(store)[stanford.SOURCE]
    assert first.startswith("no successful fetch since")
    assert second.startswith("no new day stored since")
    row = quality_rows(store).iloc[-1]
    assert row["cause"] == f"{first}; {second}"


def small_totals_from(day):
    """Counts for the stored days: no small totals before `day`, small totals from it."""
    return {stored: (200, 20) if stored >= day else (200, 0) for stored in DAYS}


def quality_run(store, monkeypatch, days_later):
    set_clock(monkeypatch, days_later)
    cli.main(["quality", "--out", str(store.backend.root.parent / "out")])


def test_a_change_day_among_the_seven_newest_gives_its_cause_next_to_the_other_causes(
    store, monkeypatch
):
    put_months(store, small_totals_from(DAYS[5]))

    quality_run(store, monkeypatch, 8)

    expected = (
        "recording of the totals changed on 2026-11-18: no small totals on "
        "2026-11-17 (0 of 200 cells have a total of 1 or 2), then small totals on "
        "2026-11-18 (20 of 200 cells have a total of 1 or 2)"
    )
    found = read_alerts(store)[stanford.SOURCE]
    assert [cause.split(" since")[0] for cause in found[:-1]] == [
        "no successful fetch",
        "no new day stored",
    ]
    assert found[-1] == expected
    assert quality_rows(store).loc[0, "cause"] == "; ".join(found)


def test_seven_newer_days_of_the_same_class_end_the_cause_and_the_alert_closes(
    store, monkeypatch
):
    gh = FakeGh()
    put_months(store, small_totals_from(DAYS[5]))
    quality_run(store, monkeypatch, 1)
    assert alert_actions(store, gh) == ["open"]
    assert len(read_alerts(store)[stanford.SOURCE]) == 1  # the change day alone

    newer = [LAST + timedelta(days=n) for n in range(1, 8)]
    seed(store, {day: FIXTURE for day in newer})
    put_months(store, small_totals_from(DAYS[5]) | {day: (200, 20) for day in newer})
    quality_run(store, monkeypatch, 2)

    assert stanford.SOURCE not in read_alerts(store)
    assert alert_actions(store, gh) == ["close"]


def test_a_month_file_that_lacks_the_column_gives_one_cause_and_keeps_the_others(
    store, monkeypatch
):
    path = store.backend.root / month_path(stanford.SOURCE, "2026-11")
    frame = pd.read_parquet(path).drop(columns=["total_aircraft_count"])
    frame.to_parquet(path, index=False)

    quality_run(store, monkeypatch, 8)

    found = read_alerts(store)[stanford.SOURCE]
    assert [cause.split(" since")[0] for cause in found[:-1]] == [
        "no successful fetch",
        "no new day stored",
    ]
    assert found[-1].startswith(
        "the check of the recorded totals could not read the month files: "
    )


def test_a_store_with_no_month_file_runs_the_check_and_gives_no_cause(store):
    (store.backend.root / month_path(stanford.SOURCE, "2026-11")).unlink()

    assert stanford.regime_causes(store) == []
