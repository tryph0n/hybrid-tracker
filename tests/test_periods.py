from datetime import date

import pytest

from app import sidebar
from tracker import periods


def test_the_sidebar_reads_its_periods_from_the_kernel_module():
    assert sidebar.PERIODS is periods.PERIODS


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        pytest.param(None, None, id="all-time"),
        pytest.param(1, date(2026, 12, 23), id="one-day"),
        pytest.param(30, date(2026, 11, 24), id="thirty-days"),
        pytest.param(365, date(2025, 12, 24), id="across-a-year"),
    ],
)
def test_a_period_starts_on_the_day_after_today_minus_its_days(days, expected):
    assert periods.first_day(days, date(2026, 12, 23)) == expected
