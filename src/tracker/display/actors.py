"""The counts of the Actors page and of the block of states on the Overview.

Plain functions on the passing rows (`Shown.rows`), with no Streamlit code: the
incidents by state and attribution level, and the first states with the count of
each level. The row that names a state is the statement of its source (record
0002, State link), so each count reads the row, never the incident as a whole.
"""

from dataclasses import dataclass

import pandas as pd

from tracker.display.labels import country_name
from tracker.display.views import (
    count_by_country,
    count_by_country_domain,
    memberships,
)

LEVELS = ("official", "assessed", "claimed")
"""The attribution levels that a state panel splits, strongest first.

`none` names no state, so it has no panel."""


@dataclass(frozen=True)
class Counts:
    """The incidents of one group of rows, in the form that the charts read."""

    incidents: int
    """The number of incidents with a row in the group."""

    in_domain: pd.DataFrame
    """The memberships of `domain_label`, for the timeline and the domain mix."""

    by_country: pd.DataFrame
    """The incidents of each country, from `count_by_country`."""

    by_country_domain: pd.DataFrame
    """The incidents of each country in each domain, from `count_by_country_domain`."""


@dataclass(frozen=True)
class StateLevel:
    """The incidents that a passing row names a state at one level."""

    counts: Counts

    attributed_by: dict[str, int]
    """The incidents of each `attributed_by` value, largest first. An empty value is left out."""


def counts_of(rows: pd.DataFrame) -> Counts:
    """Count the incidents of `rows` by country and by country and domain.

    The result also gives the domain memberships of the incidents.
    """
    return Counts(
        incidents=int(rows["cluster_id"].nunique()),
        in_domain=memberships(rows, "domain_label"),
        by_country=count_by_country(memberships(rows, "country_codes")),
        by_country_domain=count_by_country_domain(rows),
    )


def state_panels(rows: pd.DataFrame) -> pd.DataFrame:
    """List the states that a passing row names, with their incidents.

    An incident that names two states counts once in each, so the counts can add
    up to more than the number of incidents.

    Args:
        rows: The passing rows, from `Shown.rows`.

    Returns:
        One row for each state, with `code`, `state` and `incidents`, the largest
        count first and, for one count, in state name order. Empty when no row
        names a state.
    """
    found = memberships(rows, "actor_codes")
    table = (
        found["value"].value_counts().rename_axis("code").reset_index(name="incidents")
    )
    table["state"] = table["code"].map(country_name)
    table = table.sort_values(
        ["incidents", "state"], ascending=[False, True], kind="stable"
    )
    return table.reset_index(drop=True)[["code", "state", "incidents"]]


def top_states(rows: pd.DataFrame, panels: pd.DataFrame, limit: int) -> pd.DataFrame:
    """List the first states of the Actors page with the incidents of each level.

    The states, their order and their `incidents` are those of `panels`. Each
    level column is the count that `state_level` gives for the state and the
    level: the incidents with a row that names the state at that level. One pass
    over the rows gives the counts of every state.

    Args:
        rows: The passing rows, from `Shown.rows`.
        panels: The states, from `state_panels`.
        limit: The most states to list.

    Returns:
        The first `limit` rows of `panels`, with a column for each of `LEVELS`.
        Empty when `panels` is.
    """
    named = rows[["cluster_id", "attribution", "actor_codes"]].explode("actor_codes")
    named = named[named["attribution"].isin(LEVELS)].dropna(subset=["actor_codes"])
    named = named[named["actor_codes"] != ""].drop_duplicates()
    counts = named.groupby(["actor_codes", "attribution"]).size().unstack(fill_value=0)
    top = panels.head(limit).copy()
    for level in LEVELS:
        found = counts[level] if level in counts else pd.Series(dtype=int)
        top[level] = top["code"].map(found).fillna(0).astype(int)
    return top


def no_state_place(panels: pd.DataFrame, none_incidents: int) -> int:
    """Give the place of "No state named" among the expanders of the states.

    The list is ranked by incidents. A state with as many incidents as "No state
    named" comes after it, so that these incidents do not go unseen.

    Args:
        panels: The states, from `state_panels`.
        none_incidents: The incidents with no state, from `no_state_named`.

    Returns:
        The number of states with more incidents: 0 when it comes first, the
        number of states when it comes last (also with no state).
    """
    return int((panels["incidents"] > none_incidents).sum())


def state_level(rows: pd.DataFrame, code: str, level: str) -> StateLevel:
    """Give the incidents with a row that names a state at one level.

    A `claimed` or `assessed` row never counts as `official`. The domains and the
    countries come from the rows of that state and level only.

    Args:
        rows: The passing rows, from `Shown.rows`.
        code: The state, a two-letter code.
        level: One of `LEVELS`.
    """
    at_level = rows[rows["attribution"] == level]
    names_state = at_level["actor_codes"].map(lambda codes: code in codes).astype(bool)
    own = at_level[names_state]
    by = own[["cluster_id", "attributed_by"]].drop_duplicates()
    by = by[by["attributed_by"].fillna("") != ""]
    counts = by["attributed_by"].value_counts()
    return StateLevel(
        counts=counts_of(own),
        attributed_by={str(name): int(n) for name, n in counts.items()},
    )


def no_state_named(rows: pd.DataFrame) -> Counts:
    """Count the incidents where no passing row names a state.

    An incident with a `none` row and an `assessed` row for a state is not here:
    it has a panel. The domains and the countries come from the passing rows of
    the incidents.
    """
    named = set(memberships(rows, "actor_codes")["cluster_id"])
    return counts_of(rows[~rows["cluster_id"].isin(named)])
