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
        pytest.param(30, date(2026, 11, 24), id="counted-back-from-today"),
    ],
)
def test_a_period_starts_on_the_day_after_today_minus_its_days(days, expected):
    assert periods.first_day(days, date(2026, 12, 23)) == expected


@pytest.mark.parametrize(
    ("days", "code"),
    [
        pytest.param(None, "all", id="all-time"),
        pytest.param(365, "12m", id="a-year"),
        pytest.param(90, "90d", id="three-months"),
        pytest.param(30, "30d", id="one-month"),
    ],
)
def test_a_period_has_the_code_of_its_days(days, code):
    assert periods.period_code(days) == code
