"""The period filter cuts at the UTC day, whatever the time zone of the process."""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
import streamlit as st
from conftest import read_all_events
from test_app import metrics, run_app

from tracker import clock


@pytest.fixture
def far_from_utc(monkeypatch, sample_data_dir, hub_fetches, utc_plus_14):
    """Process in UTC+14. Clock set 30 minutes before midnight UTC, 29 days after the latest event.

    The local day is already the next one, so a local "today" would put the latest event
    exactly on the 30-day boundary and drop it.
    """
    latest = pd.Timestamp(read_all_events()["date"].max())
    st.cache_data.clear()
    now = (latest + pd.Timedelta(days=29, hours=23, minutes=30)).tz_localize("UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)
    yield latest


def test_today_is_the_utc_day(far_from_utc):
    assert clock.utc_today() == far_from_utc + pd.Timedelta(days=29)


def test_period_filter_and_last_30_days_share_the_utc_day(far_from_utc):
    # The newest sample event is on 2026-09-26 and the fixture clock is 29 days
    # 23 h 30 min later: the last 30 UTC days hold that one event.
    at = run_app()
    assert metrics(at)["Last 30 days"] == "1"
    at.selectbox(key="period").set_value("Last 30 days").run()
    assert not at.exception
    assert metrics(at)["Incidents"] == "1"


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        pytest.param(
            datetime(2025, 3, 5, 0, 30, 15, tzinfo=timezone(timedelta(hours=2))),
            "2025-03-04T22:30:15Z",
            id="offset-near-midnight-gives-the-day-before",
        ),
        pytest.param(
            pd.Timestamp("2025-03-04T14:46:34", tz="UTC"),
            "2025-03-04T14:46:34Z",
            id="utc-time-is-unchanged",
        ),
    ],
)
def test_utc_text_converts_the_time_to_utc_with_seconds(moment, expected):
    assert clock.utc_text(moment) == expected
