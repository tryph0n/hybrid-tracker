"""The ranking of the states of the European list by incidents.

Plain functions on frames, with no Streamlit code. The Countries affected page draws the result.
"""

import pandas as pd

from tracker.display.labels import DOMAIN_LABELS, country_name, translated
from tracker.display.views import sort_by_name
from tracker.schema import EUROPEAN_STATES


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


def country_ranking(counts: pd.DataFrame, by_domain: pd.DataFrame) -> pd.DataFrame:
    """Rank the states of the European list by incidents.

    Every state of the list has a row, also with no incident. A code outside the
    list in `counts` is left out. The rows are in rank order, and the states of
    one count, which share a rank, are in country name order. The rank is the
    position of the first state of the count, so three states at rank 2 are
    followed by rank 5.

    Args:
        counts: The incidents of each country, from `count_by_country`, with
            `code` and `events`. It may hold no row.
        by_domain: The incidents of each country in each domain, from
            `count_by_country_domain`.

    Returns:
        One row for each state, with `rank`, `code`, `country`, `events` and
        `main_domain`, from `main_domains`, empty for a state with no incident.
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
        }
    )
    table = sort_by_name(
        table, ["events", "country"], ascending=[False, True]
    ).reset_index(drop=True)
    table["rank"] = table["events"].rank(method="min", ascending=False).astype(int)
    table["main_domain"] = table["code"].map(main_domains(by_domain)).fillna("")
    return table[["rank", "code", "country", "events", "main_domain"]]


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
    ranking = country_ranking(counts, no_domain)
    found = ranking[ranking["events"] > 0].head(limit)
    return found[["code", "country", "events"]].reset_index(drop=True)
