"""The ranking of the states of the European list by incidents, with the rate per million.

Plain functions on frames, with no Streamlit code. The Countries affected page draws the result.
"""

from collections.abc import Mapping

import pandas as pd

from tracker.display.labels import DOMAIN_LABELS, country_name, translated
from tracker.display.views import sort_by_name
from tracker.schema import EUROPEAN_STATES

MIN_POPULATION = 100_000
"""The least population for which a rate per million is shown.

One incident in a state of about 40,000 people gives 25 per million, which reads
as a high rate, so a smaller state shows the count only."""

PER_MILLION = 1_000_000

RATE_FORMAT = "%.1f"
"""The format of a rate in the table."""


def main_domains(by_domain: pd.DataFrame) -> pd.Series:
    """Name the domain with the most incidents of each country, with its number.

    A cell reads like "Cyber (164)". When two or more domains share the highest
    number, the cell names each of them, in the order of the legends, because a
    choice between them would not come from the data.

    Args:
        by_domain: The incidents of each country in each domain, from
            `count_by_country_domain`. It may hold no row.

    Returns:
        The text of each country that has an incident, by code.
    """
    if by_domain.empty:
        return pd.Series(dtype=str)
    order = {label: i for i, label in enumerate(translated(DOMAIN_LABELS).values())}
    top = by_domain[
        by_domain["events"] == by_domain.groupby("code")["events"].transform("max")
    ]
    top = top.assign(position=top["domain"].map(order)).sort_values(
        ["code", "position"]
    )
    top = top.assign(text=top["domain"] + " (" + top["events"].astype(str) + ")")
    return top.groupby("code")["text"].agg(", ".join)


def country_ranking(
    counts: pd.DataFrame, population: Mapping[str, int], by_domain: pd.DataFrame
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
        by_domain: The incidents of each country in each domain, from
            `count_by_country_domain`.

    Returns:
        One row for each state, with `rank`, `code`, `country`, `events`,
        `population` (missing for a state that the table does not cover) and
        `rate`, the incidents per million people, missing for a state with no
        population figure or under `MIN_POPULATION` people, and `main_domain`,
        from `main_domains`, empty for a state with no incident.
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
    table = sort_by_name(
        table, ["events", "country"], ascending=[False, True]
    ).reset_index(drop=True)
    table["rank"] = table["events"].rank(method="min", ascending=False).astype(int)
    enough = table["population"].fillna(0) >= MIN_POPULATION
    rate = table["events"] * PER_MILLION / table["population"].astype("Float64")
    table["rate"] = rate.where(enough).astype(float)
    table["main_domain"] = table["code"].map(main_domains(by_domain)).fillna("")
    return table[
        ["rank", "code", "country", "events", "main_domain", "population", "rate"]
    ]


def top_countries(counts: pd.DataFrame, limit: int) -> pd.DataFrame:
    """List the first states of the ranking that have an incident.

    The rows and their order are those of `country_ranking`, which the Countries
    affected page draws: the most incidents first, then by country name. A state
    with no incident has no row.

    Args:
        counts: The incidents of each country, from `count_by_country`. It may
            hold no row.
        limit: The most states to list.

    Returns:
        At most `limit` rows, with `code`, `country` and `events`.
    """
    no_domain = pd.DataFrame({"code": [], "domain": [], "events": []})
    ranking = country_ranking(counts, {}, no_domain)
    found = ranking[ranking["events"] > 0].head(limit)
    return found[["code", "country", "events"]].reset_index(drop=True)
