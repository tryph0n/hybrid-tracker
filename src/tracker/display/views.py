"""Filters and headline counts of the dashboard, as plain functions on a frame.

An incident is a cluster of rows (see `tracker.pipeline.dedup`). The functions here keep
the rows of every source and never pick one row to state a value: the app shows
what each source records. The steps are:

1. `scope_rows`: the rows of the selected sources.
2. `passing_rows`: the rows that pass the filters on the fields of one source.
3. `incident_lines`: one line per incident, from the rows in scope.
4. `memberships`: the incidents that each value counts, from the passing rows.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    CATEGORY_LABELS,
    DOMAIN_LABELS,
    DRONE_PRESENCE_LABELS,
    EVENT_STATUS_LABELS,
    country_iso3,
    country_name,
)
from tracker.schema import EUROPEAN_STATES

EMPTY = "—"
BARS_NAME_PAD_PX = 24
NAME_LETTER_PX = (
    (" ", 3.6),
    ("ijlt()", 3.5),
    ("frsc", 5.1),
    ("aekvxyz", 5.6),
    ("bdghnopqu", 6.4),
    ("mw", 10.3),
    ("M", 9.2),
)
NAME_OTHER_LETTER_PX = 6.2
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Filters:
    """The values of the filters as one hashable state: the key of the shared tables.

    Each selection is sorted. No table of the page depends on the order in which
    a reader picked the values (`scope_rows` orders the sources by the source
    order, and the other filters test membership), so one state gives one key.
    An empty selection and a selection of every value stay two states.
    """

    days: int | None
    sources: tuple[str, ...]
    domains: tuple[str, ...]
    categories: tuple[str, ...]
    statuses: tuple[str, ...]
    attributions: tuple[str, ...]
    actors: tuple[str, ...]
    countries: tuple[str, ...]

    @classmethod
    def of(
        cls,
        *,
        days: int | None,
        sources: Collection[str],
        domains: Collection[str],
        categories: Collection[str],
        statuses: Collection[str],
        attributions: Collection[str],
        actors: Collection[str],
        countries: Collection[str],
    ) -> "Filters":
        """Build the state from the selections, given in any order."""
        return cls(
            days,
            tuple(sorted(sources)),
            tuple(sorted(domains)),
            tuple(sorted(categories)),
            tuple(sorted(statuses)),
            tuple(sorted(attributions)),
            tuple(sorted(actors)),
            tuple(sorted(countries)),
        )


def split_codes(cells: pd.Series) -> pd.Series:
    """Split cells of ISO codes joined by ";" into lists. An empty cell gives []."""
    return cells.fillna("").map(lambda cell: [code for code in cell.split(";") if code])


def with_code_lists(events: pd.DataFrame) -> pd.DataFrame:
    """Add `country_codes` and `actor_codes`, the lists of codes of each event."""
    return events.assign(
        country_codes=split_codes(events["countries"]),
        actor_codes=split_codes(events["actors"]),
    )


def prepare_events(events: pd.DataFrame) -> pd.DataFrame:
    """Add the label columns, the actor and country names and the code lists.

    Args:
        events: The published events, with `drone_presence` and the other
            published columns.

    Returns:
        The events with `domain_label`, `category_label`, `attribution_label`,
        `status_label`, `drone_presence_label`, `attributed_by_label`,
        `actor_names`, `country_codes`, `actor_codes`, the cluster columns and
        `country_names`. A code with no name keeps the code as its name, and an
        empty `actors` cell gives an empty name.
    """
    events = events.assign(
        domain_label=events["domain"].map(DOMAIN_LABELS),
        category_label=events["category"].map(CATEGORY_LABELS),
        attribution_label=events["attribution"].map(ATTRIBUTION_LABELS),
        status_label=events["event_status"].map(EVENT_STATUS_LABELS),
        drone_presence_label=events["drone_presence"]
        .map(DRONE_PRESENCE_LABELS)
        .fillna(""),
        attributed_by_label=events["attributed_by"].fillna(""),
        actor_names=events["actors"]
        .fillna("")
        .map(
            lambda cell: ", ".join(
                country_name(code) for code in cell.split(";") if code
            )
        ),
    )
    events = with_code_lists(with_clusters(events))
    events["country_names"] = events["country_codes"].map(
        lambda codes: ", ".join(country_name(code) for code in codes)
    )
    return events


def with_clusters(events: pd.DataFrame) -> pd.DataFrame:
    """Give each event its own cluster when the table has no cluster columns.

    Versions of the published tables before 2.2.0, and the snapshot that the
    app bundles, have no `cluster_id`: each row then counts as one incident.
    """
    if "cluster_id" in events.columns:
        return events
    return events.assign(cluster_id=events["event_id"], n_sources=1, is_canonical=True)


def overlaps(codes: pd.Series, selected: Collection[str]) -> pd.Series:
    """True where a list of codes holds at least one selected code."""
    chosen = set(selected)
    return codes.map(lambda found: bool(chosen.intersection(found)))


def scope_rows(
    events: pd.DataFrame, *, sources: Collection[str], order: Sequence[str]
) -> pd.DataFrame:
    """Keep the rows of the selected sources, in the source order.

    The source filter sets the scope: a row of another source is in no line and
    in no count. Each row gets `is_line`, true on the first row of its incident
    in the source order, and `line_date` and `line_precision`, the date and its
    precision on that row. This row gives
    the line its title, date and place (record 0004, Source order). A source
    that is not in `order` comes last.

    Args:
        events: A frame from `with_code_lists` and `with_clusters`.
        sources: The selected sources.
        order: Every source, first in the source order first.
    """
    rank = {name: place for place, name in enumerate(order)}
    rows = events[events["source"].isin(sources)]
    places = rows["source"].map(lambda name: rank.get(name, len(rank)))
    rows = rows.iloc[places.to_numpy().argsort(kind="stable")]
    is_line = ~rows["cluster_id"].duplicated()
    by_cluster = rows["cluster_id"]
    line_date = rows["date"].where(is_line).groupby(by_cluster).transform("first")
    line_precision = (
        rows["date_precision"].where(is_line).groupby(by_cluster).transform("first")
    )
    return rows.assign(
        is_line=is_line, line_date=line_date, line_precision=line_precision
    )


def passing_rows(
    scope: pd.DataFrame,
    *,
    domains: Collection[str],
    categories: Collection[str],
    statuses: Collection[str],
    attributions: Collection[str],
    actors: Collection[str] = (),
    countries: Collection[str] = (),
) -> pd.DataFrame:
    """Keep the rows of the scope that pass every filter except the period.

    A row passes when it passes all the filters together: an incident whose
    EODI row is `air` and `dismissed` and whose Leiden row is `espionage` and
    `confirmed` does not pass "domain `air`, status not `dismissed`". An
    incident is listed when one of its rows passes.

    An empty `actors` or `countries` keeps every row, also the rows that name no
    state or no country: attribution is a filter, never an inclusion test.
    """
    keep = (
        scope["domain"].isin(domains)
        & scope["category"].isin(categories)
        & scope["event_status"].isin(statuses)
        & scope["attribution"].isin(attributions)
    )
    if actors:
        keep &= overlaps(scope["actor_codes"], actors)
    if countries:
        keep &= overlaps(scope["country_codes"], countries)
    return scope[keep]


def per_source_values(
    scope: pd.DataFrame, column: str, names: Mapping[str, str]
) -> pd.Series:
    """Give the text of a field for each incident, from the rows in scope.

    The text is the value when the rows agree. Otherwise it is each value with
    the name of its source, in the source order: "Air (EODI); Espionage
    (Leiden)". An empty value shows as an em dash and its source, "— (EODI)",
    when the rows disagree. When every row is empty, the rows agree and the
    text is empty.

    Args:
        scope: A frame from `scope_rows`.
        column: The column to read.
        names: The name of each source.

    Returns:
        The texts, indexed by `cluster_id`.
    """
    found: dict[str, list[tuple[str, str]]] = {}
    texts = scope[column].fillna("").astype(str)
    for cluster, source, text in zip(
        scope["cluster_id"], scope["source"], texts, strict=True
    ):
        found.setdefault(cluster, []).append((source, text))
    values = {}
    for cluster, pairs in found.items():
        if len({text for _, text in pairs}) == 1:
            values[cluster] = pairs[0][1]
        else:
            values[cluster] = "; ".join(
                f"{text or EMPTY} ({names[source]})" for source, text in pairs
            )
    return pd.Series(values, dtype=object)


def incident_lines(
    scope: pd.DataFrame,
    passing: pd.DataFrame,
    *,
    fields: Sequence[str],
    names: Mapping[str, str],
) -> pd.DataFrame:
    """Build one line for each incident that has a passing row.

    The line gets its `date`, `end_date`, `date_precision`, `place`, `lat`,
    `lon`, `geo_precision` and `title` from the first row in scope (see `scope_rows`), and
    `line_source`, the source of that row. Each column of `fields` holds the
    text of `per_source_values`, from all the rows in scope, not only the
    passing ones: the line does not change when a filter other than the source
    filter changes. `has_country` is true when a passing row names a country.
    The lines are in the order of the first row of each incident in `scope`.

    Args:
        scope: A frame from `scope_rows`.
        passing: The rows of `scope` of the incidents to list.
        fields: The columns to combine by source.
        names: The name of each source.
    """
    listed = scope[scope["cluster_id"].isin(passing["cluster_id"])]
    base = [
        "cluster_id",
        "date",
        "end_date",
        "date_precision",
        "place",
        "lat",
        "lon",
        "geo_precision",
    ]
    lines = listed.loc[listed["is_line"], [*base, "title", "source"]].rename(
        columns={"source": "line_source"}
    )
    for column in fields:
        lines[column] = lines["cluster_id"].map(
            per_source_values(listed, column, names)
        )
    named = set(passing.loc[passing["country_codes"].map(bool), "cluster_id"])
    return lines.assign(has_country=lines["cluster_id"].isin(named))


def memberships(rows: pd.DataFrame, column: str) -> pd.DataFrame:
    """List the values of a field that each incident counts in.

    An incident counts once in each value that one of the rows gives it, so the
    counts by domain can add up to more than the number of incidents. A column of
    lists, such as `country_codes`, gives one value for each item. An empty
    value is no value.

    Args:
        rows: The passing rows, with `line_date` and `line_precision`.
        column: The column to read.

    Returns:
        One line for each incident and value, with `cluster_id`, `value` and the
        `line_date` and `line_precision` of the incident.
    """
    found = rows[["cluster_id", "line_date", "line_precision", column]].rename(
        columns={column: "value"}
    )
    found = found.explode("value").dropna(subset=["value"])
    found = found[found["value"] != ""]
    return found.drop_duplicates(["cluster_id", "value"])


def is_weekly(days: int | None) -> bool:
    """True when the timeline uses weekly bins: a period of 90 days or less."""
    return days is not None and days <= 90


def split_timeline(
    in_domain: pd.DataFrame, weekly: bool
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split the memberships of the timeline into the drawn and the left-out ones.

    A date known to the year only has no month, and a date known to the month
    only has no week: a bar of that bin would show a false peak. The precision
    is the one of the row that gives `line_date`.

    Args:
        in_domain: The memberships, from `memberships`.
        weekly: True for weekly bins, False for monthly bins.

    Returns:
        The memberships to draw, and those whose date is coarser than the bin.
    """
    coarse = ["month", "year"] if weekly else ["year"]
    left_out = in_domain["line_precision"].isin(coarse)
    return in_domain[~left_out], in_domain[left_out]


COUNTRIES_HELP = (
    "States of the European list of the data scope (43 states) that the "
    "selected incidents name."
)


def incident_noun(count: int) -> str:
    """Give "incident" for a count of 1 and "incidents" for each other count."""
    return "incident" if count == 1 else "incidents"


def count_title(count: int, text: str) -> str:
    """Build the level 4 heading of a chart: the count, "incident(s)", then the text.

    Args:
        count: The number of incidents that the chart shows.
        text: The words that follow the noun.
    """
    return f"#### {count:,} {incident_noun(count)} {text}"


def footer_text(
    *,
    repo_id: str,
    revision: str,
    revision_date: str | None,
    configured: str,
    hub_failure: str | None,
    unreachable: str,
) -> tuple[str, bool]:
    """Build the footer: the revision of the data, or why the snapshot is shown.

    Args:
        repo_id: The Hub dataset that the data comes from.
        revision: The revision of the data that the page shows.
        revision_date: The date of that revision, or None.
        configured: The revision that the app is set to read.
        hub_failure: Why the Hub was not used, or None when it was.
        unreachable: The value of `hub_failure` when the Hub gave no answer.

    Returns:
        The text, and whether it is a failure notice (shown as a paragraph)
        rather than a plain caption.
    """
    revision_note = f"revision {revision[:7]}" + (
        f" of {revision_date}" if revision_date else ""
    )
    if not hub_failure:
        return f"Data: {repo_id} on Hugging Face, {revision_note}.", False
    cause = (
        "The Hub could not be reached"
        if hub_failure == unreachable
        else f"The data could not be read at revision {configured}"
    )
    return (
        f"{cause}: showing the snapshot bundled with the app "
        f"({revision_note}). The data may be older than the published tables."
    ), True


def left_out_note(left_out: pd.DataFrame, weekly: bool) -> str:
    """Say how many incidents the bars leave out, and why. Empty when none.

    Args:
        left_out: The left-out memberships, from `split_timeline`.
        weekly: True for weekly bins, False for monthly bins.
    """
    incidents = left_out.drop_duplicates("cluster_id")
    if incidents.empty:
        return ""
    precisions = set(incidents["line_precision"])
    known = {
        frozenset({"year"}): "the year only",
        frozenset({"month"}): "the month only",
    }.get(frozenset(precisions), "the month or the year only")
    years = incidents["line_date"].dt.year.value_counts().sort_index()
    per_year = ", ".join(f"{year}: {count}" for year, count in years.items())
    count = len(incidents)
    return (
        f"{count} {incident_noun(count)} of this selection "
        f"{'are' if count > 1 else 'is'} left out of the bars, because the date "
        f"is known to {known} and the bars are "
        f"{'weekly' if weekly else 'monthly'} ({per_year}). "
        "They still count in the totals."
    )


def split_by_scope(
    in_country: pd.DataFrame, selected: Collection[str] = ()
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split country memberships into the European list and the other states.

    Args:
        in_country: The memberships of `country_codes`, from `memberships`.
        selected: The codes of the Countries filter. Empty keeps every code.

    Returns:
        The memberships of the states on the list, and those of the other
        states. Both keep only the selected codes when `selected` is set.
    """
    if selected:
        in_country = in_country[in_country["value"].isin(selected)]
    on_list = in_country["value"].isin(EUROPEAN_STATES)
    return in_country[on_list], in_country[~on_list]


def official_by_actor(rows: pd.DataFrame) -> dict[str, int]:
    """Count the incidents of each state that a passing `official` row names.

    The states come from the rows that are `official`, on the same row. An
    incident that names several states counts once for each of them. An
    incident with no state named is in no count.
    """
    official = memberships(rows[rows["attribution"] == "official"], "actor_codes")
    counts = official["value"].value_counts()
    return {str(code): int(n) for code, n in counts.items()}


def tile_helps(
    countries_help: str,
    delayed_names: Sequence[str],
    official: Mapping[str, int],
) -> dict[str, str]:
    """Build the help text of each summary tile, in tile order.

    One value feeds the help icon of a tile and its entry in the block that
    explains the tiles, so the two cannot differ.

    Args:
        countries_help: The help text of the Countries tile.
        delayed_names: The short names of the selected sources that publish with
            a delay or have stopped.
        official: The count of official attributions by state name.

    Returns:
        The help text by tile label, in the order of the tiles.
    """
    last_30 = "Compared with the 30 days before. Ignores the period filter."
    if delayed_names:
        last_30 += (
            f" Leaves out {', '.join(delayed_names)}: a source that publishes "
            "with a delay or has stopped always has fewer events in the last "
            "30 days."
        )
    if official:
        attributed = "Events a public authority attributed to a state, by state: " + (
            ", ".join(f"{name} {n:,}" for name, n in official.items()) + "."
        )
    else:
        attributed = "No event of this selection has an official attribution."
    return {
        "Incidents": "Events that more than one source reports count once.",
        "Countries": countries_help,
        "Last 30 days": last_30,
        "Officially attributed": (
            attributed + " An attribution is a statement of its author, not a fact."
        ),
    }


@dataclass(frozen=True)
class CoordinateCoverage:
    """Where the listed incidents can be seen, and which sources give coordinates.

    A source gives coordinates when at least one of its rows in scope has them.
    """

    sources_with: list[str]
    sources_without: list[str]


@dataclass(frozen=True)
class WhereSplit:
    """The listed incidents by the view that shows them.

    `located`, `countries_only` and `no_country` are disjoint and add up to
    `total`, so that no incident is left out. `at_sea` is true when every
    incident of `no_country` has `geo_precision` `sea`.
    """

    total: int
    located: int
    countries_only: int
    no_country: int
    at_sea: bool


NO_PLACE = "no place in the source"


def shown_name(short_name: str, title: str) -> str:
    """The name of a source in the app: its short name, a dash, then its title.

    When the title starts with the short name followed by a comma or a space, that
    start is not repeated.

    Args:
        short_name: The short name of the source in the registry.
        title: The title of the source in the registry.

    Returns:
        The short name, " — ", then the title or the rest of it.
    """
    if title.startswith(short_name) and title[
        len(short_name) : len(short_name) + 1
    ] in {
        ",",
        " ",
    }:
        title = title[len(short_name) + 1 :].lstrip()
    return f"{short_name} — {title}"


def month_note(lines: pd.DataFrame, days: int | None, names: Mapping[str, str]) -> str:
    """Say which sources give some dates to the month or year only.

    Args:
        lines: The lines of `incident_lines` of the selected sources, before the
            period filter.
        days: Length of the period filter in days, None for all time.
        names: The shown name of each source, in the order of the registry.

    Returns:
        The note, or "" for all time or when no line has a `month` or `year`
        date precision.
    """
    if days is None:
        return ""
    named = set(
        lines.loc[lines["date_precision"].isin(["month", "year"]), "line_source"]
    )
    if not named:
        return ""
    listed = ", ".join(shown for name, shown in names.items() if name in named)
    return (
        f"Some dates are known to the month or year only ({listed}): the event "
        "is dated the 1st of the month the source gives, or 1 January when it "
        "gives the year only. Such an event counts in a period only if that "
        "date falls inside it, so an event of the month that contains the "
        "period start can be left out."
    )


def has_point(rows: pd.DataFrame) -> pd.Series:
    """Tell for each row whether it has a point: both a latitude and a longitude.

    Args:
        rows: Rows with `lat` and `lon` columns.

    Returns:
        A boolean series on the index of `rows`.
    """
    return rows["lat"].notna() & rows["lon"].notna()


def stacked_incidents(located: pd.DataFrame) -> int:
    """Count the incidents that share their point with another incident.

    Args:
        located: One row for each incident, with `lat` and `lon` columns.

    Returns:
        The number of rows whose latitude and longitude another row also has.
    """
    return int(located.duplicated(["lat", "lon"], keep=False).sum())


def coordinate_coverage(scope: pd.DataFrame) -> CoordinateCoverage:
    """Split the sources of the rows in scope by whether they give coordinates."""
    row_coordinates = has_point(scope)
    with_coordinates = set(scope.loc[row_coordinates, "source"])
    sources = list(dict.fromkeys(scope["source"]))
    return CoordinateCoverage(
        sources_with=[name for name in sources if name in with_coordinates],
        sources_without=[name for name in sources if name not in with_coordinates],
    )


def without_place(lines: pd.DataFrame) -> pd.DataFrame:
    """The lines with no coordinates and no country, in the order of `lines`."""
    has_coordinates = has_point(lines)
    return lines[~has_coordinates & ~lines["has_country"]]


def where_split(lines: pd.DataFrame) -> WhereSplit:
    """Count the lines by the view that shows them.

    Args:
        lines: The lines from `incident_lines`.
    """
    has_coordinates = has_point(lines)
    nowhere = without_place(lines)
    return WhereSplit(
        total=len(lines),
        located=int(has_coordinates.sum()),
        countries_only=int((~has_coordinates & lines["has_country"]).sum()),
        no_country=len(nowhere),
        at_sea=bool((nowhere["geo_precision"] == "sea").all()),
    )


def split_line(split: WhereSplit, *, countries_pointer: str | None = "bars") -> str:
    """The line that says where each listed incident is shown.

    A part with no incident has no pointer.

    Args:
        split: The counts from `where_split`.
        countries_pointer: Where the incidents of a country only are shown, or
            None when nothing shows them.
    """

    def part(count: int, text: str, pointer: str | None) -> str:
        if not count:
            return f"0 {text}"
        return f"{count:,} {text} ({pointer})" if pointer else f"{count:,} {text}"

    unit = incident_noun(split.total)
    last = "at sea only" if split.at_sea else "with no country"
    return (
        f"{split.total:,} {unit}: "
        + part(split.located, "at a place", "map")
        + ", "
        + part(split.countries_only, "in a country only", countries_pointer)
        + ", "
        + part(split.no_country, last, "listed below")
    )


@dataclass(frozen=True)
class CountryOnly:
    """The incidents with a country and no point, by country and domain.

    `counts` has one line for each state of the European list and domain, with
    `code`, `domain`, `solid` (incidents that name only this country) and
    `hatched` (incidents that also name other countries). `outside` holds the
    memberships of the other states that these incidents name. `several` is the
    number of incidents of `counts` that name several countries.
    """

    counts: pd.DataFrame
    outside: pd.DataFrame
    several: int


def country_only(
    rows: pd.DataFrame, lines: pd.DataFrame, selected: Collection[str] = ()
) -> CountryOnly:
    """Count the incidents with a country and no coordinates.

    An incident counts once in each country that it names and once in each of
    its domains. It is hatched when its passing rows name more than one
    country, on the list and the Countries filter or not.

    Args:
        rows: The passing rows, with `line_date` and `domain_label`.
        lines: The lines from `incident_lines`.
        selected: The codes of the Countries filter. Empty keeps every code.
    """
    no_point = ~has_point(lines)
    shown = set(lines.loc[no_point & lines["has_country"], "cluster_id"])
    mine = rows[rows["cluster_id"].isin(shown)]
    named = memberships(mine, "country_codes")
    several = named.groupby("cluster_id")["value"].nunique() > 1
    on_list, outside = split_by_scope(named, selected)
    domains = memberships(mine, "domain_label").rename(columns={"value": "domain"})
    pairs = on_list.rename(columns={"value": "code"})[["cluster_id", "code"]].merge(
        domains[["cluster_id", "domain"]], on="cluster_id"
    )
    pairs["hatched"] = pairs["cluster_id"].map(several).astype(bool)
    counts = (
        pairs.groupby(["code", "domain"])["hatched"]
        .agg(hatched="sum", total="size")
        .reset_index()
    )
    counts["hatched"] = counts["hatched"].astype(int)
    counts["solid"] = counts["total"].astype(int) - counts["hatched"]
    return CountryOnly(
        counts=counts[["code", "domain", "solid", "hatched"]],
        outside=outside,
        several=int(pairs.loc[pairs["hatched"], "cluster_id"].nunique()),
    )


def domain_hover(domain: str, country: str, solid: int, hatched: int) -> str:
    """The hover text of one domain in one country: its count and its split."""
    total = solid + hatched
    unit = "incident" if total == 1 else "incidents"
    return (
        f"{domain}<br>{total:,} {unit}: {solid:,} name only {country}, "
        f"{hatched:,} also name other countries"
    )


@dataclass(frozen=True)
class GridRow:
    """One row of the grid of counts under the bars.

    `domain` is None for the row of all domains. `texts` and `hovers` have one
    entry for each country, in the order of the bars; a country with no
    incident has the empty text and the empty hover.
    """

    domain: str | None
    name: str
    texts: list[str]
    hovers: list[str]


def bars_grid(
    counts: pd.DataFrame, domains: Collection[str], countries: Sequence[str]
) -> list[GridRow]:
    """The grid of the counts under the bars of the incidents in a country only.

    Args:
        counts: `CountryOnly.counts`.
        domains: The domains in the order of the legend. A domain with no
            incident in `counts` has no row.
        countries: The codes of the countries, in the order of the bars.

    Returns:
        The row "All domains", then one row for each domain of `counts`. A
        domain cell is the solid plus the hatched count.
    """
    by_country = (counts["solid"] + counts["hatched"]).groupby(counts["code"]).sum()
    rows = [
        GridRow(
            domain=None,
            name="All domains",
            texts=[f"{by_country[code]:,}" for code in countries],
            hovers=[
                f"All domains<br>{country_name(code)}: {by_country[code]:,} "
                f"{'incident' if by_country[code] == 1 else 'incidents'}"
                for code in countries
            ],
        )
    ]
    for domain in [d for d in domains if d in set(counts["domain"])]:
        own = counts[counts["domain"] == domain].set_index("code")
        solids = own["solid"].astype(int).to_dict()
        hatcheds = own["hatched"].astype(int).to_dict()
        texts, hovers = [], []
        for code in countries:
            if code not in solids:
                texts.append("")
                hovers.append("")
                continue
            solid, hatched = solids[code], hatcheds[code]
            texts.append(f"{solid + hatched:,}")
            hovers.append(domain_hover(domain, country_name(code), solid, hatched))
        rows.append(GridRow(domain=domain, name=domain, texts=texts, hovers=hovers))
    return rows


def no_country_places(lines: pd.DataFrame) -> list[tuple[str, int]]:
    """The places, as the source writes them, of the lines with no country or point.

    Returns:
        Each place with its number of incidents, the largest count first, then
        by place from A to Z. An empty place reads `NO_PLACE`.
    """
    places = without_place(lines)["place"].fillna("").replace("", NO_PLACE)
    counts = places.value_counts()
    return sorted(
        ((str(p), int(n)) for p, n in counts.items()), key=lambda x: (-x[1], x[0])
    )


def no_country_title(split: WhereSplit) -> str | None:
    """The heading of the block of the incidents with no point and no country.

    Returns:
        The heading, or None when no incident is in that block.
    """
    if not split.no_country:
        return None
    unit = incident_noun(split.no_country)
    kind = "at sea only, no country" if split.at_sea else "with no country"
    return f"{split.no_country:,} {unit} {kind} (no point on the map, no bar)"


def no_country_line(split: WhereSplit, places: Sequence[tuple[str, int]]) -> str:
    """The line that lists the places of the incidents with no country."""
    start = "At sea only, no country" if split.at_sea else "With no country"
    return f"{start}: " + ", ".join(f"{place} ({n:,})" for place, n in places) + "."


def source_date(value: Any) -> str:
    """A date of the quality table as shown: a day, a minute in UTC, or "".

    A value of one day stays a day, because the source gives no time. A value
    with a time shows to the minute in UTC. A missing value gives an empty text.
    """
    if value is None or pd.isna(value) or value == "":
        return ""
    text = str(value)
    if DAY.fullmatch(text):
        return text
    try:
        moment = pd.Timestamp(text)
    except ValueError:
        return text
    moment = moment.tz_localize("UTC") if moment.tzinfo is None else moment
    return moment.tz_convert("UTC").strftime("%Y-%m-%d %H:%M UTC")


def latest_dates(quality: pd.DataFrame | None) -> dict[str, tuple[str, str]]:
    """The shown `downloaded_at` and `updated_by_source` of each source.

    Takes the newest row of each source (by `run_at`). Gives no entry when the
    table is missing or lacks the date columns.
    """
    wanted = {"source", "run_at", "downloaded_at", "updated_by_source"}
    if quality is None or not wanted <= set(quality.columns):
        return {}
    newest = quality.sort_values("run_at").groupby("source").tail(1)
    return {
        str(row.source): (
            source_date(row.downloaded_at),
            source_date(row.updated_by_source),
        )
        for row in newest.itertuples()
    }


def published_sources(
    events: pd.DataFrame, order: Sequence[str], tables: Collection[str] = ()
) -> list[str]:
    """The sources that have rows in the published events, in the source order.

    Args:
        events: The published events.
        order: Every source of the registry, first in the source order first.
        tables: Sources that have data in a published table of their own, not in
            the events (a context source). They are listed too.
    """
    present = set(events["source"]) | set(tables)
    return [name for name in order if name in present]


COVERS = {"day": "day", "approximate": "day", "month": "month", "year": "year"}
"""What a date of each precision covers."""

WIDTH = {"day": 0, "month": 1, "year": 2}


@dataclass(frozen=True)
class SourceStop:
    """The last day that a frozen source covers: after it, the bars leave it out."""

    source: str
    last_day: pd.Timestamp
    covers: str
    """What the date that sets `last_day` covers: "day", "month" or "year"."""

    shown: bool
    """True when `last_day` is inside the shown period."""


def last_covered_days(own: pd.DataFrame) -> pd.Series:
    """The last day that each row covers: a month or year date covers its whole span."""
    precision = own["date_precision"]
    return (
        own["date"]
        .mask(precision == "month", own["date"] + pd.offsets.MonthEnd(0))
        .mask(precision == "year", own["date"] + pd.offsets.YearEnd(0))
    )


def source_stops(
    events: pd.DataFrame,
    passing: pd.DataFrame,
    *,
    reasons: Mapping[str, str],
    today: pd.Timestamp,
    days: int | None,
) -> list[SourceStop]:
    """Find the sources whose end can make the bars look lower.

    A source is concerned when it has a `gap_reason` (a static source, or a live
    source that publishes with a delay), has a row in `passing` (the rows of
    the selected sources that pass every filter except the period) and covers no
    day from today on. Its last covered day reads every row of the source in
    `events`, whatever the filters are.

    Args:
        events: Every published event, with a `date` column of timestamps.
        passing: The result of `passing_rows`.
        reasons: The `gap_reason` of each source, in the order of the result. A
            source with an empty reason is never concerned.
        today: The UTC day.
        days: Length of the period filter in days, None for all time.

    Returns:
        One stop for each concerned source.
    """
    present = set(passing["source"])
    stops = []
    for name, reason in reasons.items():
        own = events[events["source"] == name]
        if not reason or name not in present or own.empty:
            continue
        ends = last_covered_days(own)
        last = ends.max()
        if last >= today:
            continue
        covers = max(
            own.loc[ends == last, "date_precision"].map(COVERS), key=WIDTH.__getitem__
        )
        shown = days is None or last > today - pd.Timedelta(days=days)
        stops.append(SourceStop(name, last, covers, shown))
    return stops


def stop_text(stop: SourceStop, name: str, reason: str) -> str:
    """Say where a frozen source stops, why, and what the bars do after that."""
    last = stop.last_day
    when = {
        "day": f"{last.day} {last:%B %Y}",
        "month": f"{last:%B %Y}",
        "year": f"{last:%Y}",
    }[stop.covers]
    return (
        f"{name} covers events up to {when}. {reason} After "
        "that date the bars leave out this source, so a lower bar after it does "
        "not mean fewer incidents."
    )


def stop_mark(last_day: pd.Timestamp, weekly: bool) -> pd.Timestamp:
    """The date between the bar of the bin that holds `last_day` and the next bar.

    Each bar is drawn centred on the first day of its bin, so the gap between two
    bars is centred on the middle of the bin.
    """
    current = last_day.to_period("W" if weekly else "M")
    start, following = current.start_time, (current + 1).start_time
    return start + (following - start) / 2


@dataclass(frozen=True)
class ChartNotes:
    """The text of a chart split in a warning and details.

    `visible` is the warning, shown as body text (empty when there is none).
    `blocks` are the details, as pairs of a label and its paragraphs: each pair
    is one block that opens on a tap, closed when the page loads.
    """

    visible: str
    blocks: tuple[tuple[str, tuple[str, ...]], ...]


def timeline_notes(stop_texts: Sequence[str], left_out: str) -> ChartNotes:
    """Split the note of the timeline in its warning and its blocks.

    Args:
        stop_texts: One paragraph for each source that stops.
        left_out: The note on the incidents that the bars leave out, or an empty
            string.

    Returns:
        The warning, then "How to read the counts", then "Where each source
        stops" when at least one source stops.
    """
    visible = (
        "Counts follow source coverage, not only reality: each source covers its "
        "own period (see the Sources table)."
    )
    if stop_texts:
        visible += " A lower bar after a source stops does not mean fewer incidents."
    reading = [
        (
            "An incident counts in each domain that one of its sources gives it, "
            "so the counts by domain can add up to more than the number of "
            "incidents."
        )
    ]
    if left_out:
        reading.append(left_out)
    blocks = [("How to read the counts", tuple(reading))]
    if stop_texts:
        blocks.append(("Where each source stops", tuple(stop_texts)))
    return ChartNotes(visible, tuple(blocks))


def map_notes(
    stacked: int, names_with: Sequence[str], names_without: Sequence[str]
) -> ChartNotes:
    """Split the note of the points map in its two blocks, with no warning.

    Args:
        stacked: The count of incidents on the map that share their place with
            other events.
        names_with: The shown names of the sources with coordinates.
        names_without: The shown names of the sources with no coordinates.

    Returns:
        The blocks "Markers and legend" and "Sources with and without
        coordinates".
    """
    markers = []
    if stacked:
        markers.append(
            f"{stacked:,} of the incidents on the map share their place with "
            "other events: hover over a marker to see how many are there. "
            "The Events table lists them all."
        )
    markers += [
        (
            "An event has one marker for each domain that one of its sources "
            "gives it, at the same place."
        ),
        (
            "The legend lists only the domains of the events that have "
            "coordinates: it is not the Domain filter."
        ),
    ]
    sources = [f"Sources with coordinates: {', '.join(names_with)}."]
    if names_without:
        sources.append(f"Sources with no coordinates: {', '.join(names_without)}.")
    return ChartNotes(
        "",
        (
            ("Markers and legend", tuple(markers)),
            ("Sources with and without coordinates", tuple(sources)),
        ),
    )


def count_by_country(in_country: pd.DataFrame) -> pd.DataFrame:
    """Incidents per country, from the memberships of `country_codes`.

    An incident that one source puts in two countries, or that two sources put
    in two countries, counts in both.
    """
    counts = (
        in_country["value"]
        .value_counts()
        .rename_axis("code")
        .reset_index(name="events")
    )
    counts["country"] = counts["code"].map(country_name)
    counts["iso3"] = counts["code"].map(country_iso3)
    return counts


def outside_note(
    outside: pd.DataFrame, selected: Collection[str], on_list_empty: bool
) -> str:
    """The sentence that names the states outside the list that incidents name.

    Args:
        outside: The memberships of the states outside the list.
        selected: The codes of the Countries filter.
        on_list_empty: True when no state of the list is counted.

    Returns:
        The sentence, or "" when the incidents name no such state.
    """
    counts = count_by_country(outside).sort_values(
        ["events", "country"], ascending=[False, True], kind="stable"
    )
    if counts.empty:
        return ""
    named = ", ".join(
        f"{name} ({n:,})" for name, n in zip(counts["country"], counts["events"])
    )
    start = (
        "The Countries filter selects states outside the list"
        if selected and on_list_empty
        else "The incidents also name states outside the list"
    )
    return f"{start}, not counted here: {named}."


def country_only_caption(
    total: int, bars: CountryOnly, selected: Collection[str]
) -> str:
    """The caption of the bars: its limit, then the sentences that apply.

    Args:
        total: The incidents with a country and no point.
        bars: The counts from `country_only`.
        selected: The codes of the Countries filter.
    """
    text = (
        "Incidents with a country and no point on the map, states of the European "
        "list only. An incident counts once in each country and each domain that "
        "its sources give it."
    )
    added = int((bars.counts["solid"] + bars.counts["hatched"]).sum())
    if added > total:
        text += f" The bars add up to {added:,}, more than the {total:,} incidents."
    if bars.several:
        text += (
            f" {bars.several:,} of these {total:,} incidents name several "
            "countries: their parts are hatched."
        )
    if not bars.counts.empty:
        text += (
            " The bars use a linear scale, so small parts can be too thin to see: "
            "the grid under them gives every count. The first row counts all "
            "domains and keeps that count when a domain is hidden. A click on a "
            "domain in the legend hides its bars and its row; a double-click "
            "shows it alone, with the scale fitted to it."
        )
    note = outside_note(bars.outside, selected, bars.counts.empty)
    return f"{text} {note}".strip()


def sources_table(
    events: pd.DataFrame,
    quality: pd.DataFrame | None,
    listed: list[str],
    context: dict[str, tuple[date, date] | None],
    sources: Mapping[str, Any],
) -> pd.DataFrame:
    """One row per listed source.

    A context source has no event: its Events cell is empty, and its From and To
    are the first and the newest day of its table, empty when its month files
    cannot be read. Events stays a number column.

    Args:
        events: The prepared events.
        quality: The quality table of the data, or None.
        listed: The names of the sources to list, in order.
        context: The first and the newest day of each context source, or None.
        sources: The registry: each value has `short_name`, `title`, `refresh`, `kind`, `table`,
            `licence` and `homepage`.
    """
    dates = latest_dates(quality)
    rows = []
    for name in listed:
        source = sources[name]
        own = events[events["source"] == name]
        if source.table == "context":
            count, (first, last) = None, context.get(name) or (None, None)
        else:
            count = len(own)
            first, last = own["date"].min().date(), own["date"].max().date()
        rows.append(
            {
                "Short name": source.short_name,
                "Source": source.title,
                "Update": source.refresh
                or ("Daily refresh" if source.kind == "live" else "Frozen snapshot"),
                "Events": count,
                "Downloaded": dates.get(name, ("", ""))[0],
                "Updated by source": dates.get(name, ("", ""))[1],
                "From": first,
                "To": last,
                "Licence": source.licence,
                "Link": source.homepage,
            }
        )
    table = pd.DataFrame(rows)
    return table.astype({"Events": "Int64"}) if rows else table


def recent_counts(
    passing: pd.DataFrame, delayed: Collection[str], today: pd.Timestamp
) -> tuple[int, int]:
    """The incidents of the last 30 days and of the 30 days before.

    A source that publishes with a delay is left out: its recent days are not
    yet complete. An incident counts once, on its `line_date`.

    Args:
        passing: The rows that pass every filter except the period.
        delayed: The names of the sources that publish with a delay.
        today: The UTC day.

    Returns:
        The count of the days after `today` minus 30, then the count of the 30
        days before those.
    """
    line_dates = passing[~passing["source"].isin(delayed)].drop_duplicates(
        "cluster_id"
    )["line_date"]
    last_30 = (line_dates > today - pd.Timedelta(days=30)).sum()
    previous_30 = (
        (line_dates > today - pd.Timedelta(days=60))
        & (line_dates <= today - pd.Timedelta(days=30))
    ).sum()
    return int(last_30), int(previous_30)


def bars_min_width(countries: int, largest: int = 0) -> int:
    """The least width, in pixels, of the bars of the incidents in a country only.

    It gives each country room for its name turned 90 degrees and for its
    largest number in the grid. With counts of up to 3 digits, the 43 states of
    the European list need 798 px, less than the 820 px of the main block at
    1280 px wide with the sidebar open, so a desktop shows them all with no
    sideways scroll. A count of 4 digits widens the columns.

    Args:
        countries: The number of countries on the horizontal axis.
        largest: The largest number of the grid.
    """
    column = max(16, 4 * len(f"{largest:,}") + 3)
    return column * countries + 110


def name_px(name: str) -> int:
    """The room in pixels for a country name turned 90 degrees at size 12.

    It is an estimate of the drawn length from the width of each kind of
    letter, fitted to the 43 European names, plus a pad for the tick and for the
    error of the fit, so that the name keeps at least 8 px to the grid under it.

    Args:
        name: The country name on the horizontal axis of the bars.
    """
    width = sum(
        next(
            (px for letters, px in NAME_LETTER_PX if char in letters),
            NAME_OTHER_LETTER_PX,
        )
        for char in name
    )
    return round(width) + BARS_NAME_PAD_PX


LINE_FIELDS = [
    "domain_label",
    "category_label",
    "status_label",
    "drone_presence_label",
    "attribution_label",
    "actor_names",
    "attributed_by_label",
    "country_names",
]


@dataclass(frozen=True)
class Shown:
    """The tables of one filter state when at least one event passes.

    `outside` and `left_out` are the inputs of the Countries help and of the
    timeline note: the page builds both texts at each run, so a text never comes
    from the cache of another session.
    """

    rows: pd.DataFrame
    lines: pd.DataFrame
    listed: pd.DataFrame
    in_domain: pd.DataFrame
    timeline: pd.DataFrame
    left_out: pd.DataFrame
    by_country: pd.DataFrame
    outside: pd.DataFrame
    official: dict[str, int]
    official_count: int
    delayed_names: list[str]
    link_sources: list[str]
    last_30: int
    previous_30: int
    bars: CountryOnly


@dataclass(frozen=True)
class Tables:
    """What the page shows for one filter state: shared by the sessions, read only."""

    month_note: str
    stops: list[SourceStop]
    shown: Shown | None


def add_link_columns(
    lines: pd.DataFrame, listed: pd.DataFrame, link_sources: Sequence[str]
) -> None:
    """Add to `lines` one `link_<source>` column with the URL of each incident.

    Args:
        lines: The incident lines, changed in place.
        listed: The rows in scope of the incidents in `lines`.
        link_sources: The sources that get a column.
    """
    for name in link_sources:
        own = listed[listed["source"] == name].drop_duplicates("cluster_id")
        links = own.set_index("cluster_id")["url"].to_dict()
        lines[f"link_{name}"] = [
            links.get(cluster, "") for cluster in lines["cluster_id"]
        ]


def build_tables(
    events: pd.DataFrame,
    today: pd.Timestamp,
    filters: Filters,
    order: Sequence[str],
    *,
    short_names: Mapping[str, str],
    shown_names: Mapping[str, str],
    gap_reasons: Mapping[str, str],
) -> Tables:
    """Compute the tables of the page for one filter state.

    The result is never changed after it is built: the page shares it between
    sessions, so the link columns are added here.

    Args:
        events: The prepared events of the revision.
        today: The UTC day: the period filter and the "Last 30 days" figure depend
            on it.
        filters: The values of the filters.
        order: The sources that the data holds, first in the source order first.
        short_names: The short name of each source.
        shown_names: The name of each source in the page, made to be told apart.
        gap_reasons: The reason of each source that has a gap at its end, empty
            for a source with no gap. A source with a reason publishes with a delay
            or no more.

    Returns:
        The tables, with `shown` None when no event passes.
    """
    scope = scope_rows(events, sources=filters.sources, order=order)
    passing = passing_rows(
        scope,
        domains=filters.domains,
        categories=filters.categories,
        statuses=filters.statuses,
        attributions=filters.attributions,
        actors=filters.actors,
        countries=filters.countries,
    )
    delayed = [name for name in order if gap_reasons[name]]
    month_lines = incident_lines(scope, passing, fields=[], names=short_names)
    month = month_note(month_lines, filters.days, shown_names)
    stops = source_stops(
        events,
        passing,
        reasons={name: gap_reasons[name] for name in order},
        today=today,
        days=filters.days,
    )
    rows = (
        passing
        if filters.days is None
        else passing[passing["line_date"] > today - pd.Timedelta(days=filters.days)]
    )
    if rows.empty:
        return Tables(month, stops, None)
    lines = incident_lines(
        scope, rows, fields=LINE_FIELDS, names=short_names
    ).sort_values("date", ascending=False, kind="stable")
    listed = scope[scope["cluster_id"].isin(lines["cluster_id"])]
    selected = [name for name in order if name in filters.sources]
    add_link_columns(lines, listed, selected)
    in_list, outside = split_by_scope(
        memberships(rows, "country_codes"), filters.countries
    )
    last_30, previous_30 = recent_counts(passing, delayed, today)
    in_domain = memberships(rows, "domain_label")
    timeline, left_out = split_timeline(in_domain, is_weekly(filters.days))
    shown = Shown(
        rows=rows,
        lines=lines,
        listed=listed,
        in_domain=in_domain,
        timeline=timeline,
        left_out=left_out,
        by_country=count_by_country(in_list),
        outside=outside,
        official=official_by_actor(rows),
        official_count=int(
            rows.loc[rows["attribution"] == "official", "cluster_id"].nunique()
        ),
        delayed_names=[short_names[name] for name in selected if gap_reasons[name]],
        link_sources=selected,
        last_30=last_30,
        previous_30=previous_30,
        bars=country_only(rows, lines, filters.countries),
    )
    return Tables(month, stops, shown)
