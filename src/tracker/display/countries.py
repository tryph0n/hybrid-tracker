"""The ranking of the states of the European list by incidents or by the rate per million.

Plain functions on frames, with no Streamlit code. The Countries affected page draws the result.
"""

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from tracker.display.labels import country_name
from tracker.schema import EUROPEAN_STATES

MIN_POPULATION = 100_000
"""The least population for which a rate per million is shown.

One incident in a state of about 40,000 people gives 25 per million, which reads
as a high rate, so a smaller state shows the count only."""

PER_MILLION = 1_000_000


def country_ranking(
    counts: pd.DataFrame, population: Mapping[str, int]
) -> pd.DataFrame:
    """Rank the states of the European list by incidents, with the rate per million.

    Every state of the list has a row, also with no incident. A code outside the
    list in `counts` is left out. The rows are in rank order, and the states of
    one count, which share a rank, are in country name order. The rank is the
    position of the first state of the count, so three states at rank 2 are
    followed by rank 5.

    Args:
        counts: The incidents of each country, from `count_by_country`, with
            `code` and `events`. It may hold no row.
        population: The population of each state of the reference year, by
            two-letter code. A state with no key has no figure.

    Returns:
        One row for each state, with `rank`, `code`, `country`, `events`,
        `population` (missing for a state that the table does not cover) and
        `rate`, the incidents per million people, missing for a state with no
        population figure or under `MIN_POPULATION` people.
    """
    by_code = (
        counts.set_index("code")["events"] if len(counts) else pd.Series(dtype=int)
    )
    codes = pd.Series(sorted(EUROPEAN_STATES), name="code")
    table = pd.DataFrame(
        {
            "code": codes,
            "country": codes.map(country_name),
            "events": codes.map(by_code).fillna(0).astype(int),
            "population": pd.array(
                [population.get(code) for code in codes], dtype="Int64"
            ),
        }
    )
    table = table.sort_values(
        ["events", "country"], ascending=[False, True], kind="stable"
    ).reset_index(drop=True)
    table["rank"] = table["events"].rank(method="min", ascending=False).astype(int)
    enough = table["population"].fillna(0) >= MIN_POPULATION
    rate = table["events"] * PER_MILLION / table["population"].astype("Float64")
    table["rate"] = rate.where(enough).astype(float)
    return table[["rank", "code", "country", "events", "population", "rate"]]


RATE_STEP = Decimal("0.1")
"""The step of the rate in the ranking table, one decimal."""

RATE_FORMAT = "%.1f"
"""The format of a rate in the table.

`RATE_STEP` rounds to the same decimal, so change both together.
"""


def shown_rate(rate: float) -> Decimal:
    """Round a rate as the ranking table writes it.

    The table writes `%.1f` with `toFixed`, which rounds the exact value of the
    float half up. Python's own rounding goes half to even, so `Decimal` rounds
    here, and two states share a rank only when the table shows the same text.
    """
    return Decimal(rate).quantize(RATE_STEP, rounding=ROUND_HALF_UP)


def rank_by_rate(ranking: pd.DataFrame) -> pd.DataFrame:
    """Order a ranking by the rate per million, highest first, and rank it again.

    States with the same rate at one decimal share a rank and are in country name
    order; the next rank skips, as for the count. A state with no rate comes
    last, in name order, with no rank.

    Args:
        ranking: The ranking, from `country_ranking`.

    Returns:
        The same columns and rows, in rate order, with `rank` as a nullable
        integer: missing for a state with no rate.
    """
    table = ranking.copy()
    table["_shown"] = table["rate"].map(
        lambda rate: float(shown_rate(rate)) if pd.notna(rate) else rate
    )
    table = table.sort_values(
        ["_shown", "country"],
        ascending=[False, True],
        kind="stable",
        na_position="last",
    )
    table["rank"] = table["_shown"].rank(method="min", ascending=False).astype("Int64")
    return table.drop(columns="_shown").reset_index(drop=True)
