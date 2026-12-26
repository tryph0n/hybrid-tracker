"""The counts of the Actors page and of the block of states on the Overview.

Plain functions on the passing rows (`Shown.rows`), with no Streamlit code: the
incidents by state and attribution level, the first states with the count of
each level, and the rows of the threat groups that the sources name. The row
that names a state is the statement of its source (record 0002, State link), so
each count reads the row, never the incident as a whole.
"""

from dataclasses import dataclass

import pandas as pd

from tracker.display.labels import SOURCE_NAMES, country_name
from tracker.display.views import (
    count_by_country,
    count_by_country_domain,
    member,
    memberships,
    published_sources,
    sort_by_name,
)
from tracker.schema import COUNTRY_FROM_CLUSTER, ORIGIN_NOTE, name_list
from tracker.sources import SOURCES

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
    table = sort_by_name(table, ["incidents", "state"], ascending=[False, True])
    return table.reset_index(drop=True)[["code", "state", "incidents"]]


def top_states(rows: pd.DataFrame, panels: pd.DataFrame) -> pd.DataFrame:
    """List the states of the Actors page with the incidents of each level.

    The states, their order and their `incidents` are those of `panels`. Each
    level column is the count that `state_level` gives for the state and the
    level: the incidents with a row that names the state at that level. The rows
    of one level are read once, for every state.

    Args:
        rows: The passing rows, from `Shown.rows`.
        panels: The states, from `state_panels`.

    Returns:
        The rows of `panels`, with a column for each of `LEVELS` and `origin_only`
        (`origin_only_counts`). Empty when
        `panels` is.
    """
    top = panels.copy()
    for level in LEVELS:
        found = memberships(rows[rows["attribution"] == level], "actor_codes")
        top[level] = (
            top["code"].map(found["value"].value_counts()).fillna(0).astype(int)
        )
    top["origin_only"] = (
        origin_only_counts(rows).reindex(top["code"]).fillna(0).to_numpy(dtype=int)
    )
    return top


def origin_only_counts(rows: pd.DataFrame) -> pd.Series:
    """Count, for each state, the incidents that name it only as the origin of a group.

    A row holds the words `ORIGIN_NOTE` inside `attributed_by`, so the test is
    a substring, not an equality. An incident counts for a state when at least
    one of its rows names the state with these words and no row names it
    without them: another row is a statement that does not rest on the origin
    of a group.

    Args:
        rows: The passing rows, from `Shown.rows`.

    Returns:
        The incidents of each state code, with no entry for a state that has none.
    """
    named = rows[["cluster_id", "actor_codes", "attributed_by"]].assign(
        origin=rows["attributed_by"].fillna("").str.contains(ORIGIN_NOTE, regex=False)
    )
    named = named.explode("actor_codes").dropna(subset=["actor_codes"])
    named = named[named["actor_codes"] != ""]
    by_incident = named.groupby(["actor_codes", "cluster_id"])["origin"].all()
    return (
        by_incident.groupby(level="actor_codes").sum().astype(int).loc[lambda n: n > 0]
    )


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


def with_no_state_row(
    top: pd.DataFrame, none_incidents: int, limit: int | None, label: str
) -> pd.DataFrame:
    """Put the row "No state named" among the first states, at its place.

    The place is `no_state_place` on the rows of `top`, the same as the place of
    its expander on the Actors page. The list is cut after `limit` rows: when
    the place is under `limit`, the row takes it and the last state leaves; at
    `limit` or more the row is cut. With no limit the list keeps every state and
    the row. The row has no state, so its level cells and its `origin_only`
    cell are empty (`<NA>`), not 0: no level and no origin applies to it. `top`
    is not changed.

    Args:
        top: The states, from `top_states`.
        none_incidents: The incidents with no state, from `no_state_named`.
        limit: The most rows to list, or None for no limit: every state and the row.
        label: The text of the row in the `state` column.

    Returns:
        A new frame with the columns of `top`, at most `limit` rows, and the
        level columns and `origin_only` as nullable integers. The row "No state named" has the
        code "".
    """
    states = top.astype({column: "Int64" for column in (*LEVELS, "origin_only")})
    place = no_state_place(states, none_incidents)
    row = pd.DataFrame(
        [{"code": "", "state": label, "incidents": none_incidents}],
        columns=list(states.columns),
    ).astype(states.dtypes.to_dict())
    return pd.concat(
        [states.iloc[:place], row, states.iloc[place:]], ignore_index=True
    ).iloc[:limit]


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
    return counts_of(rows[~member(rows["cluster_id"], named)])


def group_names(events: pd.DataFrame) -> pd.Series:
    """Split the `actor_name` cells into lists of group names.

    An empty or missing cell gives an empty list.
    """
    return events["actor_name"].map(name_list)


def source_names_of(events: pd.DataFrame) -> list[str]:
    """Give the short names of the sources of `events`, in the order of the sources."""
    keys = published_sources(events, list(SOURCES))
    return [SOURCE_NAMES[key] for key in keys]


def sources_naming_groups(events: pd.DataFrame) -> list[str]:
    """List the sources that have at least one row with a group.

    Args:
        events: The published rows, all of them and not the selection.

    Returns:
        The short names of these sources, in the order of the sources. Empty
        when no row names a group.
    """
    named = events[group_names(events).map(bool)]
    return source_names_of(named)


def group_rows(
    rows: pd.DataFrame, table: pd.DataFrame | None, galaxy: str
) -> pd.DataFrame:
    """List the threat groups that the passing rows name, with their incidents.

    An incident that names two groups counts once under each, and an incident
    that two sources name with one group counts once, so the counts can add up
    to more than the incidents with a group. Each value is as the table holds
    it: an empty value stays empty.

    Args:
        rows: The passing rows, from `Shown.rows`, with `actor_name` and
            `source`.
        table: The `threat_actors` table, or None when it could not be read.
        galaxy: The text that gives a country of the MISP galaxy as its source.

    Returns:
        One row for each group, the largest count first and, for one count, in
        group name order, with `group`, `incidents` and `sources` (the short
        names joined by ", "). With a table, also `aliases` (a list, empty when
        the group has none or no row), `country` (the name of the country),
        `country_by` (`galaxy` or the publisher) and `words` (the words of the
        publisher), each empty when the table gives none. Empty when no row
        names a group.
    """
    named = rows.assign(group_list=group_names(rows))
    incidents = (
        memberships(named, "group_list")["value"]
        .value_counts()
        .rename_axis("group")
        .reset_index(name="incidents")
    )
    pairs = named[["group_list", "source"]].explode("group_list").dropna()
    sources = {
        name: ", ".join(source_names_of(own))
        for name, own in pairs.groupby("group_list")
    }
    incidents["sources"] = incidents["group"].map(sources)
    if table is not None:
        incidents = incidents.join(_group_table(incidents["group"], table, galaxy))
    incidents = sort_by_name(incidents, ["incidents", "group"], ascending=[False, True])
    return incidents.reset_index(drop=True)


def _group_table(groups: pd.Series, table: pd.DataFrame, galaxy: str) -> pd.DataFrame:
    """Give the aliases and the country of each group, in the order of `groups`."""
    own = table.set_index("actor").reindex(groups)
    own.index = groups.index
    country = own["country"].fillna("")
    from_galaxy = own["country_source"] == COUNTRY_FROM_CLUSTER
    publisher = own["country_publisher"].fillna("")
    quote = own["country_quote"].fillna("")
    return pd.DataFrame(
        {
            "aliases": own["aliases"].map(
                lambda cell: list(cell) if pd.api.types.is_list_like(cell) else []
            ),
            "country": country.map(lambda code: country_name(code) if code else ""),
            "country_by": publisher.mask(from_galaxy, galaxy),
            "words": quote,
        }
    )
