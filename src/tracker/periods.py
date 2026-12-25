"""The periods of the period filter, shared by the app and the data run."""

from datetime import date, timedelta
from typing import overload

PERIODS: dict[str, int | None] = {"all": None, "12m": 365, "90d": 90, "30d": 30}
"""The days of each period, by the code that the link carries. `None` is all time."""


@overload
def first_day(days: int, today: date) -> date: ...
@overload
def first_day(days: None, today: date) -> None: ...
@overload
def first_day(days: int | None, today: date) -> date | None: ...
def first_day(days: int | None, today: date) -> date | None:
    """The first day that a period counts, counting back from `today`.

    A day is in the period when it is after `today - days`, as the period filter
    of the events reads it, so `today` and the `days - 1` days before it.

    Args:
        days: The days of the period, or `None` for all time.
        today: The UTC day that the period ends on.

    Returns:
        The first day, or `None` when the period has no start.
    """
    return None if days is None else today - timedelta(days=days - 1)


def period_code(days: int | None) -> str:
    """The code of the period with these days, such as `30d`.

    Args:
        days: The days of a period of `PERIODS`, or `None` for all time.
    """
    return next(code for code, length in PERIODS.items() if length == days)
