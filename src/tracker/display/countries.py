"""The ranking of the states of the European list by incidents, with a rate per million.

Plain functions on frames, with no Streamlit code. The Countries affected page draws the result.
"""

from collections.abc import Mapping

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
