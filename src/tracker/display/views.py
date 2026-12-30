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
from itertools import chain
from typing import Any, Literal, cast, get_args

import numpy as np
import pandas as pd

from tracker import periods
from tracker.display import formats
from tracker.display.i18n import LazyString, gettext, lazy_gettext, ngettext
from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    ATTRIBUTION_MEANINGS,
    CATEGORY_LABELS,
    DATE_PRECISION_LABELS,
    DOMAIN_LABELS,
    DRONE_PRESENCE_LABELS,
    EVENT_STATUS_LABELS,
    EVENT_STATUS_MEANINGS,
    FIELD_LABELS,
    PLACE_PRECISION_LABELS,
    SOURCE_NAMES,
    country_name,
    translated,
    update_mode,
)
from tracker.schema import (
    APPROXIMATE,
    ATTRIBUTIONS,
    CATEGORIES,
    CATEGORY_DOMAINS,
    COARSE_PRECISIONS,
    COARSER_THAN_MONTH,
    COVERS_FORMAT,
    COVERS_ORDER,
    DATE_PRECISIONS,
    DAY_FORMAT,
    DOMAINS,
    EUROPEAN_STATES,
    EVENT_STATUSES,
    GEO_PRECISIONS,
    PRECISION_COVERS,
    PUBLISHED_COLUMNS,
    QUALITY_DOWNLOADED_AT,
    QUALITY_LAST_FETCH_AT,
    QUALITY_LATEST_EVENT_DATE,
    QUALITY_ROWS,
    QUALITY_ROWS_ADDED,
    QUALITY_ROWS_REMOVED,
    QUALITY_RUN_AT,
    QUALITY_SOURCE,
    QUALITY_UPDATED_BY_SOURCE,
    SCOPE_START,
    code_list,
    last_covered_days,
)
from tracker.sources import SOURCES

EMPTY = "—"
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


DEFAULT_STATUSES = ["confirmed", "unconfirmed"]
"""The event statuses that the Event status filter selects at its default."""


def default_selection(published: Sequence[str]) -> dict[str, list[str]]:
    """Return the options that each filter selects at its default, by filter.

    The keys are the fields of `Filters`, which are also the keys of the sidebar
    widgets. The lists keep the order of the options. This is the one place that
    defines the default of these filters: the sidebar, the warm-up of the
    server and the static front page all read it.

    Args:
        published: The sources that the data holds, in the source order.
    """
    return {
        "sources": list(published),
        "domains": list(DOMAINS),
        "categories": list(CATEGORIES),
        "actors": [],
        "attributions": list(ATTRIBUTIONS),
        "statuses": list(DEFAULT_STATUSES),
        "countries": [],
    }


def default_filters(published: Sequence[str]) -> Filters:
    """Return the filters of the dashboard at their defaults.

    The period is all the data. The warm-up of the server and the static front
    page start from this state, and so does the sidebar through
    `default_selection`, so they show the same figures.

    Args:
        published: The sources that the data holds, in the source order.
    """
    return Filters.of(days=None, **default_selection(published))


def published_csv(rows: pd.DataFrame) -> str:
    """Write the CSV of published rows: the published columns, dates as stored days.

    Args:
        rows: Prepared events, with `date` and `end_date` as timestamps.

    Returns:
        The columns of `PUBLISHED_COLUMNS` in their order, `date` and `end_date`
        as text in `DAY_FORMAT` (an empty cell for a missing date), so that
        `schema.read_csv` reads back the published file.
    """
    return rows.assign(
        date=rows["date"].dt.strftime(DAY_FORMAT),
        end_date=rows["end_date"].dt.strftime(DAY_FORMAT),
    )[PUBLISHED_COLUMNS].to_csv(index=False)


def split_codes(cells: pd.Series) -> pd.Series:
    """Split cells of ISO codes joined by ";" into lists. An empty cell gives []."""
    return cells.map(code_list)


def with_code_lists(events: pd.DataFrame) -> pd.DataFrame:
    """Add `country_codes` and `actor_codes`, the lists of codes of each event."""
    return events.assign(
        country_codes=split_codes(events["countries"]),
        actor_codes=split_codes(events["actors"]),
    )


def prepare_events(events: pd.DataFrame) -> pd.DataFrame:
    """Add the label columns, the actor and country names and the code lists.

    Reads the published events whole: `date` and `end_date` become timestamps, and
    a revision that has no `drone_presence` column gets an empty one. The input
    frame is left unchanged, because the sessions and the languages share it.

    Args:
        events: The published events, with the published columns (`drone_presence`
            may be missing).

    Returns:
        The events with `date` and `end_date` as timestamps, `domain_label`, `category_label`, `attribution_label`,
        `status_label`, `drone_presence_label`, `attributed_by_label`,
        `actor_names`, `country_codes`, `actor_codes`, the cluster columns,
        `n_records` (the number of rows of the cluster) and `country_names`. A code
        with no name keeps the code as its name, and an empty `actors` cell gives an
        empty name.
    """
    events = events.assign(
        date=pd.to_datetime(events["date"]),
        end_date=pd.to_datetime(events["end_date"]),
    )
    if "drone_presence" not in events:
        events["drone_presence"] = None
    events = events.assign(
        domain_label=events["domain"].map(translated(DOMAIN_LABELS)),
        category_label=events["category"].map(translated(CATEGORY_LABELS)),
        attribution_label=events["attribution"].map(translated(ATTRIBUTION_LABELS)),
        status_label=events["event_status"].map(translated(EVENT_STATUS_LABELS)),
        drone_presence_label=events["drone_presence"]
        .map(translated(DRONE_PRESENCE_LABELS))
        .fillna(""),
        attributed_by_label=events["attributed_by"].fillna(""),
        actor_names=events["actors"].map(
            lambda cell: ", ".join(country_name(code) for code in code_list(cell))
        ),
    )
    events = with_code_lists(with_clusters(events))
    events["country_names"] = events["country_codes"].map(
        lambda codes: ", ".join(country_name(code) for code in codes)
    )
    clusters = factorize_all(events["cluster_id"].to_numpy(dtype=object))[0]
    events["n_records"] = np.bincount(clusters)[clusters]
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


def factorize_all(values: np.ndarray, sort: bool = False) -> tuple[np.ndarray, Any]:
    """Give the integer code of each value, a missing value having a code of its own.

    `pd.factorize` codes a missing value -1, which would read the last item of an
    array that is indexed by the codes.
    """
    return pd.factorize(values, sort=sort, use_na_sentinel=False)


def scope_rows(
    events: pd.DataFrame, *, sources: Collection[str], order: Sequence[str]
) -> pd.DataFrame:
    """Keep the rows of the selected sources, in the source order, then by date.

    The source filter sets the scope: a row of another source is in no line and
    in no count. Each row gets `is_line`, true on the first row of its incident
    in this order, and `line_date` and `line_precision`, the date and its
    precision on that row. This row gives
    the line its title, date and place (record 0004, Source order): the earliest
    row of the first source. Rows of one source on one day keep the order of the
    published table, which is the order of `event_id`. A source that is not in
    `order` comes last.

    Args:
        events: A frame from `with_code_lists` and `with_clusters`.
        sources: The selected sources.
        order: Every source, first in the source order first.
    """
    rank = {name: place for place, name in enumerate(order)}
    kept = np.flatnonzero(events["source"].isin(sources).to_numpy())
    codes, names = factorize_all(events["source"].iloc[kept].to_numpy(dtype=object))
    places = np.array([rank.get(name, len(rank)) for name in names], dtype=int)[codes]
    dates = events["date"].iloc[kept].to_numpy()
    rows = events.iloc[kept[np.lexsort((dates, places))]]
    # Each incident gets a code in the order of its first row, so the first row of
    # the incident with code k is `first[k]`.
    incident, _ = factorize_all(rows["cluster_id"].to_numpy(dtype=object))
    first = np.unique(incident, return_index=True)[1]
    is_line = np.zeros(len(rows), dtype=bool)
    is_line[first] = True
    precision = rows["date_precision"]
    line_date = pd.Series(
        rows["date"].to_numpy()[first][incident],
        index=rows.index,
        dtype=rows["date"].dtype,
    )
    line_precision = pd.Series(
        precision.to_numpy(dtype=object)[first][incident],
        index=rows.index,
        dtype=precision.dtype,
    )
    no_incident = rows["cluster_id"].isna()
    if no_incident.any():
        line_date = line_date.mask(no_incident)
        line_precision = line_precision.mask(no_incident)
    scoped: pd.DataFrame = rows.assign(
        is_line=is_line, line_date=line_date, line_precision=line_precision
    )
    return scoped


SCOPE_COLUMNS = ["source", "cluster_id", "date", "date_precision"]
"""The columns that `scope_rows` reads."""

FILTER_COLUMNS = [
    "domain",
    "category",
    "event_status",
    "attribution",
    "actor_codes",
    "country_codes",
]
"""The columns that `passing_rows` reads."""

TIMELY_COLUMNS = [*SCOPE_COLUMNS, *FILTER_COLUMNS]
"""The columns that `recent_counts` and `month_dated_in_windows` need, with the
scope and the filters: a frame of these columns is cheaper to slice than the events."""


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


def search_incidents(rows: pd.DataFrame, text: str) -> set[str]:
    """Give the incidents that have a title or a place with the typed text.

    The text is matched as plain text (a `(` or a `*` is a character, not a
    pattern), with no regard to case. An incident matches when the title or the
    place of any of its rows matches, because each source gives its own title and
    place. A text of spaces only matches every incident, as an empty text does.

    Args:
        rows: The rows in scope of the incidents to search, with `cluster_id`,
            `title` and `place`.
        text: The text that the reader typed.

    Returns:
        The `cluster_id` of each matching incident.
    """
    needle = text.strip()
    if not needle:
        return set(rows["cluster_id"])
    found = rows["title"].str.contains(
        needle, case=False, regex=False, na=False
    ) | rows["place"].str.contains(needle, case=False, regex=False, na=False)
    return set(rows.loc[found, "cluster_id"])


def search_groups(groups: pd.DataFrame, text: str) -> pd.DataFrame:
    """Keep the groups that have the typed text in their name or in one alias.

    The text is matched as plain text with no regard to case, as
    `search_incidents` does. Each alias is matched alone, so a text that runs
    from the end of one alias into the next matches nothing. A text of spaces
    only keeps every group, as an empty text does.

    Args:
        groups: The groups, with `group` and, when the table of the groups was
            read, `aliases`, a list for each group. With no `aliases` column
            only the names match.
        text: The text that the reader typed.

    Returns:
        The matching rows of `groups`, in their order.
    """
    needle = text.strip()
    if not needle:
        return groups
    found = groups["group"].str.contains(needle, case=False, regex=False, na=False)
    if "aliases" in groups.columns:
        aliases = groups["aliases"].explode().dropna()
        hit = aliases[aliases.str.contains(needle, case=False, regex=False)].index
        found = found | groups.index.isin(hit)
    return groups[found]


def cc_by_rows(
    listed: pd.DataFrame, events: pd.DataFrame, open_sources: Collection[str]
) -> pd.DataFrame:
    """Keep the rows of the CC BY file: those of an `open` source.

    `n_sources` becomes the number of `open` sources that have a row in the
    cluster in `events`, in scope or not: the loaded data also holds the
    NonCommercial rows, and its `n_sources` counts them. `cluster_id` and
    `is_canonical` stay as loaded.

    Args:
        listed: The rows in scope of the listed incidents.
        events: The loaded events, every row.
        open_sources: The keys of the sources of the `open` family.

    Returns:
        The `open` rows of `listed`, in their order.
    """
    counts = (
        events[events["source"].isin(open_sources)]
        .groupby("cluster_id")["source"]
        .nunique()
    )
    rows = listed[listed["source"].isin(open_sources)]
    return rows.assign(n_sources=rows["cluster_id"].map(counts).astype("int64"))


@dataclass(frozen=True)
class Panel:
    """What the detail panel of one incident shows.

    `n_records` is the number of rows of the cluster in the loaded data, and
    `n_sources` the number of their sources, so both also count the sources outside
    the filters. `period` holds the first and the last day that the records of the
    first source in scope give, None when they give one day or when this source has
    one record: its block then shows its dates. Each item of
    `rows` is one in-scope row of the cluster, in the source order, with the
    stored text of each column of `PUBLISHED_COLUMNS`. The item of `words` at
    the same position gives, for each field that the Incidents table shows as
    words (a key of `PANEL_WORDS`), the words of the table, and for the
    latitude and longitude (`PANEL_COORDINATES`), their text with the decimal mark
    of the page language, and for `date` and `end_date` (`PANEL_DATES`), their text
    at the precision of the row, and for `geo_precision` and `date_precision`
    (`PANEL_PRECISIONS`), the word of the value, empty when the value is empty.
    """

    n_records: int
    n_sources: int
    period: tuple[str, str] | None
    rows: list[dict[str, str]]
    words: list[dict[str, str]]


PANEL_WORDS = {
    "domain": "domain_label",
    "category": "category_label",
    "event_status": "status_label",
    "drone_presence": "drone_presence_label",
    "attribution": "attribution_label",
    "countries": "country_names",
    "actors": "actor_names",
}


PANEL_COORDINATES = ("lat", "lon")

PANEL_DATES = ("date", "end_date")

PANEL_PRECISIONS = {
    "geo_precision": PLACE_PRECISION_LABELS,
    "date_precision": DATE_PRECISION_LABELS,
}
"""The label map of each precision that the panel shows as a word. They are not in
`PANEL_WORDS`: the Incidents table has no column for them."""


def precision_word(labels: dict[str, LazyString], value: str) -> str:
    """The word of a precision in the language of the page; an empty value stays empty."""
    return str(labels[value]) if value else ""


def field_text(value: Any) -> str:
    """The text of one field: a date as `YYYY-MM-DD`, a missing value as an empty text."""
    if pd.isna(value):
        return ""
    if isinstance(value, pd.Timestamp):
        return value.strftime(DAY_FORMAT)
    return str(value)


APPROXIMATE_MARK = "~"
"""The mark after the day of an `approximate` date. It comes last, so that the texts
of the dates sort by their text in the order of the dates."""


def date_text(value: Any, precision: Any) -> str:
    """The text of a date at its precision, for a page that shows what the source records.

    A `day` is `YYYY-MM-DD`, a `month` is `YYYY-MM`, a `year` is `YYYY`, and an
    `approximate` date is the day with `APPROXIMATE_MARK`. The same precision
    applies to `end_date` (decision record 0004, Date rule). A missing date gives an
    empty text.

    Args:
        value: A timestamp, or a missing value.
        precision: The `date_precision` of the row.
    """
    if pd.isna(value):
        return ""
    text: str = value.strftime(COVERS_FORMAT[PRECISION_COVERS[precision]])
    return text + APPROXIMATE_MARK if precision == APPROXIMATE else text


def date_texts(dates: pd.Series, precisions: pd.Series) -> pd.Series:
    """The `date_text` of each date, on the index of `dates`."""
    return pd.Series(
        [date_text(day, precision) for day, precision in zip(dates, precisions)],
        index=dates.index,
        dtype=object,
    )


def incident_panel(
    lines: pd.DataFrame, listed: pd.DataFrame, positions: Sequence[int]
) -> Panel | None:
    """Give the panel of the incident at the chosen line of the table.

    Args:
        lines: The incident lines in the order of the table, from `incident_lines`.
        listed: The rows in scope of those incidents, in the source order.
        positions: The chosen row positions of the table (the selection).

    Returns:
        The panel of the first chosen line, or None when no line is chosen or the
        position is not in `lines`: the rows of the table change with the
        filters and the search, so an old position can point past the end.
    """
    if not positions or not 0 <= positions[0] < len(lines):
        return None
    line = lines.iloc[positions[0]]
    rows = listed[listed["cluster_id"] == line["cluster_id"]]
    several = int((rows["source"] == rows["source"].iloc[0]).sum()) > 1
    period = None
    if several and pd.notna(line["end_date"]):
        precision = line["date_precision"]
        period = (
            date_text(line["date"], precision),
            date_text(line["end_date"], precision),
        )
    return Panel(
        n_records=int(rows["n_records"].iloc[0]),
        n_sources=int(rows["n_sources"].iloc[0]),
        period=period,
        rows=[
            {column: field_text(row[column]) for column in PUBLISHED_COLUMNS}
            for _, row in rows.iterrows()
        ],
        words=[
            {field: field_text(row[label]) for field, label in PANEL_WORDS.items()}
            | {
                column: formats.decimal_text(field_text(row[column]))
                for column in PANEL_COORDINATES
            }
            | {
                column: date_text(row[column], row["date_precision"])
                for column in PANEL_DATES
            }
            | {
                column: precision_word(labels, field_text(row[column]))
                for column, labels in PANEL_PRECISIONS.items()
            }
            for _, row in rows.iterrows()
        ],
    )


def member(column: pd.Series, values: Collection[Any]) -> pd.Series:
    """Tell for each item of a column of texts whether `values` holds it.

    Use it for a long list of ids in a column with no missing value, such as
    `cluster_id`: it gives the same result as `Series.isin`, which is slow on a
    column of Arrow strings (3 to 8 ms on the 1841 events, against 0.5 ms for a
    set lookup). For a short list of values, `isin` is faster, because this
    function reads each item of the column in Python.
    """
    held = set(values)
    return pd.Series(
        [item in held for item in column.to_numpy(dtype=object)],
        index=column.index,
        dtype=bool,
    )


def per_source_values(
    scope: pd.DataFrame, column: str, names: Mapping[str, str]
) -> pd.Series:
    """Give the text of a field for each incident, from the rows in scope.

    The text is the value when the rows agree. Otherwise it is each value with
    the name of its source, in the source order: "Air (EODI); Espionage
    (Leiden)". A value that several rows of one source give shows once. An empty
    value shows as an em dash and its source, "— (EODI)", when the rows disagree.
    When every row is empty, the rows agree and the text is empty.

    Args:
        scope: A frame from `scope_rows`.
        column: The column to read.
        names: The name of each source.

    Returns:
        The texts, indexed by `cluster_id`.
    """
    clusters = scope["cluster_id"].to_numpy(dtype=object)
    sources = scope["source"].to_numpy(dtype=object)
    texts = scope[column].fillna("").astype(str).to_numpy(dtype=object)
    cluster_codes, cluster_ids = factorize_all(clusters)
    first_row = np.unique(cluster_codes, return_index=True)[1]
    text_codes = factorize_all(texts)[0]
    differs = text_codes != text_codes[first_row][cluster_codes]
    values = pd.Series(texts[first_row], index=cluster_ids, dtype=object)
    pairs: dict[int, dict[str, None]] = {}
    for place in np.flatnonzero(np.isin(cluster_codes, cluster_codes[differs])):
        text = texts[place]
        part = f"{text or EMPTY} ({names[sources[place]]})"
        pairs.setdefault(int(cluster_codes[place]), {})[part] = None
    for code, parts in pairs.items():
        values.iloc[code] = "; ".join(parts)
    return values


def last_days(listed: pd.DataFrame) -> pd.Series:
    """Give the last day of each incident that has several rows of its first source.

    The day is the latest `end_date` of these rows, or their latest `date` when that
    is later or when they have no end date.

    Args:
        listed: Rows from `scope_rows`.

    Returns:
        The days, indexed by `cluster_id`. An incident with one row of its first
        source has none: this row gives its own dates.
    """
    clusters, _ = factorize_all(listed["cluster_id"].to_numpy(dtype=object))
    sources, _ = factorize_all(listed["source"].to_numpy(dtype=object))
    first = np.unique(clusters, return_index=True)[1]
    of_first = sources == sources[first][clusters]
    several = of_first & (np.bincount(clusters, weights=of_first)[clusters] > 1)
    rows = listed[several]
    days = rows[["date", "end_date"]].max(axis=1)
    latest: pd.Series = days.groupby(rows["cluster_id"].to_numpy(dtype=object)).max()
    return latest


def incident_lines(
    scope: pd.DataFrame,
    passing: pd.DataFrame,
    *,
    fields: Sequence[str],
    names: Mapping[str, str],
    listed: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build one line for each incident that has a passing row.

    The line gets its `date`, `end_date`, `date_precision`, `place`, `lat`,
    `lon`, `geo_precision` and `title` from the first row in scope (see
    `scope_rows`), and `line_source`, the source of that row. When this source has
    several rows, `end_date` is the last day that they give, empty when they are all
    on one day. Each column of `fields` holds the text of `per_source_values`, from
    all the rows in scope, not only the passing ones: the line does not change when a
    filter other than the source filter changes. `has_country` is true when a passing
    row names a country.
    The lines are in the order of the first row of each incident in `scope`.

    Args:
        scope: A frame from `scope_rows`.
        passing: The rows of `scope` of the incidents to list.
        fields: The columns to combine by source.
        names: The name of each source.
        listed: The rows of `scope` of the incidents of `passing`, when the
            caller holds them already.
    """
    if listed is None:
        listed = scope[member(scope["cluster_id"], passing["cluster_id"])]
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
    lasts = last_days(listed)
    last = lasts.reindex(lines["cluster_id"].to_numpy(dtype=object)).to_numpy()
    several = member(lines["cluster_id"], lasts.index)
    lines["end_date"] = lines["end_date"].mask(several, last)
    lines["end_date"] = lines["end_date"].mask(several & (last == lines["date"]))
    for column in fields:
        values = per_source_values(listed, column, names)
        places = values.index.get_indexer(
            pd.Index(lines["cluster_id"].to_numpy(dtype=object))
        )
        lines[column] = values.to_numpy()[places]
    named = set(
        passing.loc[passing["country_codes"].map(bool), "cluster_id"].to_numpy(
            dtype=object
        )
    )
    return lines.assign(has_country=member(lines["cluster_id"], named))


def first_of_each(frame: pd.DataFrame, keys: Sequence[str]) -> pd.DataFrame:
    """Keep the first row of each combination of the `keys` columns, in order.

    It gives the same rows as `DataFrame.drop_duplicates(keys)`, which is slow on
    columns of Arrow strings: each column is turned into integer codes first.
    A missing value is one value, as in `drop_duplicates`.
    """
    combined = np.zeros(len(frame), dtype=np.int64)
    for column in keys:
        codes, uniques = factorize_all(frame[column].to_numpy(dtype=object))
        combined = combined * (len(uniques) + 1) + codes
    return frame.iloc[np.sort(np.unique(combined, return_index=True)[1])]


def explode_lists(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    """Give one row for each item of a column of lists, like `DataFrame.explode`.

    `explode` takes about 1.5 ms on the 1841 events, mostly to join its parts.
    A column of texts stays as it is. A column that holds other items than lists
    goes to `explode`. An empty list gives no row, where
    `explode` gives a missing value, which the callers drop.
    """
    values = frame[column]
    if values.dtype != object:
        return frame
    lists = values.to_numpy()
    if not all(isinstance(item, list) for item in lists):
        return frame.explode(column)
    sizes = np.fromiter(map(len, lists), dtype=np.int64, count=len(lists))
    return frame.iloc[np.repeat(np.arange(len(frame)), sizes)].assign(
        **{
            column: np.fromiter(
                chain.from_iterable(lists), dtype=object, count=int(sizes.sum())
            )
        }
    )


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
    found = explode_lists(found, "value")
    value = found["value"].to_numpy(dtype=object)
    found = found[pd.notna(value) & (value != "")]
    return first_of_each(found, ["cluster_id", "value"])


def is_weekly(days: int | None) -> bool:
    """True when the timeline uses weekly bins: a period of 90 days or less."""
    return days is not None and days <= 90


def split_timeline(
    in_domain: pd.DataFrame, weekly: bool
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split the memberships of the timeline into the drawn and the left-out ones.

    A date known to the year only has no month, and a date known to the month
    only has no week: a bar of that bin would show a false peak. The precision
    is the one of the row that gives `line_date`. An incident that starts
    before `SCOPE_START` is left out too: the tracker does not cover the years
    before, and a few such incidents would stretch the bars over months with no
    other incident.

    Args:
        in_domain: The memberships, from `memberships`.
        weekly: True for weekly bins, False for monthly bins.

    Returns:
        The memberships to draw, and those whose date is coarser than the bin
        or before the start of the scope.
    """
    coarse = COARSE_PRECISIONS if weekly else COARSER_THAN_MONTH
    left_out = in_domain["line_precision"].isin(coarse) | before_scope(
        in_domain["line_date"]
    )
    return in_domain[~left_out], in_domain[left_out]


def before_scope(dates: pd.Series) -> pd.Series:
    """Tell which dates are before the first day of the scope of the tracker."""
    return dates < pd.Timestamp(SCOPE_START)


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
    official = memberships(
        rows[["cluster_id", "line_date", "line_precision", "actor_codes"]][
            rows["attribution"] == "official"
        ],
        "actor_codes",
    )
    counts = official["value"].value_counts()
    return {str(code): int(n) for code, n in counts.items()}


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


def has_point(rows: pd.DataFrame) -> pd.Series:
    """Tell for each row whether it has a point: both a latitude and a longitude.

    Args:
        rows: Rows with `lat` and `lon` columns.

    Returns:
        A boolean series on the index of `rows`.
    """
    return rows["lat"].notna() & rows["lon"].notna()


@dataclass(frozen=True)
class Place:
    """One place of the points map: its point, its incidents and their domains.

    `incidents` holds the located lines of the place, the newest first.
    `domain_counts` maps each domain label of these incidents to the number of
    incidents in it, in the order of the labels given to `places`: an incident
    in two domains counts in both.
    """

    lat: float
    lon: float
    incidents: pd.DataFrame
    domain_counts: dict[str, int]

    @property
    def count(self) -> int:
        """The number of incidents at the place."""
        return len(self.incidents)


def places(
    located: pd.DataFrame, in_domain: pd.DataFrame, order: Sequence[str]
) -> list[Place]:
    """Group the located incidents by their point.

    Args:
        located: One line for each incident with a point, with `lat`, `lon`,
            `date`, `title` and `cluster_id`.
        in_domain: The memberships of the domains, from `memberships`.
        order: The domain labels in the order of the legend.

    Returns:
        One place for each distinct `lat` and `lon`, the one with the most
        incidents first, then by `lat` and `lon`. The counts of the places add up
        to the number of lines of `located`.
    """
    rank = {label: n for n, label in enumerate(order)}
    domains = in_domain.merge(located[["cluster_id", "lat", "lon"]], on="cluster_id")
    counts: dict[tuple[float, float], dict[str, int]] = {}
    by_domain = domains.groupby(["lat", "lon", "value"]).size().reset_index(name="n")
    for lat, lon, label, n in by_domain.itertuples(index=False):
        counts.setdefault((lat, lon), {})[label] = int(n)
    newest = located.sort_values(["date", "title"], ascending=[False, True])
    found = []
    for key, incidents in newest.groupby(["lat", "lon"], sort=False):
        lat, lon = cast(tuple[float, float], key)
        mine = counts.get((lat, lon), {})
        found.append(
            Place(
                lat=float(lat),
                lon=float(lon),
                incidents=incidents,
                domain_counts=dict(sorted(mine.items(), key=lambda x: rank[x[0]])),
            )
        )
    return sorted(found, key=lambda place: (-place.count, place.lat, place.lon))


def coordinate_coverage(scope: pd.DataFrame) -> CoordinateCoverage:
    """Split the sources of the rows in scope by whether they give coordinates."""
    row_coordinates = has_point(scope)
    with_coordinates = set(scope.loc[row_coordinates, "source"])
    sources = list(dict.fromkeys(scope["source"]))
    return CoordinateCoverage(
        sources_with=[name for name in sources if name in with_coordinates],
        sources_without=[name for name in sources if name not in with_coordinates],
    )


WherePart = Literal["located", "country", "none"]
"""The code of a part of the split, from `where_part`: written once."""

WHERE_PARTS: tuple[WherePart, ...] = get_args(WherePart)
"""The codes of the parts of the split, from `where_part`."""

PlaceCode = Literal["all", WherePart]
"""The code of a tile of the split: `WHERE_PARTS` and `all`, the total."""


def where_part(lines: pd.DataFrame) -> pd.Series:
    """Give the part of the split of each line: a point, a country only, or neither.

    A line with a point is `located`. A line with no point and a country is
    `country`. A line with neither is `none`.

    Args:
        lines: The lines from `incident_lines`.

    Returns:
        A series of codes from `WHERE_PARTS`, on the index of `lines`.
    """
    has_coordinates = has_point(lines)
    part = pd.Series("none", index=lines.index, dtype="object")
    part[lines["has_country"]] = "country"
    part[has_coordinates] = "located"
    return part


def without_place(lines: pd.DataFrame) -> pd.DataFrame:
    """The lines with no coordinates and no country, in the order of `lines`."""
    return lines[where_part(lines) == "none"]


def where_split(lines: pd.DataFrame) -> WhereSplit:
    """Count the lines by the view that shows them.

    Args:
        lines: The lines from `incident_lines`.
    """
    counts = where_part(lines).value_counts()
    nowhere = without_place(lines)
    return WhereSplit(
        total=len(lines),
        located=int(counts.get("located", 0)),
        countries_only=int(counts.get("country", 0)),
        no_country=len(nowhere),
        at_sea=bool((nowhere["geo_precision"] == "sea").all()),
    )


@dataclass(frozen=True)
class CountryOnly:
    """The incidents with a country and no point, by country and domain.

    `counts` has one line for each state of the European list and domain, with
    `code`, `domain`, `solid` (incidents that name only this country) and
    `hatched` (incidents that also name other countries). `outside` holds the
    memberships of the other states that these incidents name. `several` is the
    number of incidents of `counts` that name several countries. `no_point` has
    one line for each state of `counts` with `code` and `events`: the incidents
    of the state with no point, each one once, whatever its number of domains.
    """

    counts: pd.DataFrame
    outside: pd.DataFrame
    several: int
    no_point: pd.DataFrame


def country_only(
    rows: pd.DataFrame, lines: pd.DataFrame, selected: Collection[str] = ()
) -> CountryOnly:
    """Count the incidents with a country and no coordinates.

    An incident counts once in each country that it names and once in each
    domain of the rows that name that country (`country_domain_pairs`). It is
    hatched when its passing rows name more than one country, on the list and
    the Countries filter or not.

    Args:
        rows: The passing rows, with `line_date` and `domain_label`.
        lines: The lines from `incident_lines`.
        selected: The codes of the Countries filter. Empty keeps every code.
    """
    no_point = ~has_point(lines)
    shown = set(
        lines.loc[no_point & lines["has_country"], "cluster_id"].to_numpy(dtype=object)
    )
    mine = rows[
        ["cluster_id", "line_date", "line_precision", "country_codes", "domain_label"]
    ][member(rows["cluster_id"], shown)]
    named = memberships(mine, "country_codes")
    several_codes, several_ids = factorize_all(
        named["cluster_id"].to_numpy(dtype=object)
    )
    several = set(several_ids[np.bincount(several_codes) > 1])
    on_list, outside = split_by_scope(named, selected)
    pairs = country_domain_pairs(mine)
    pairs = pairs[pairs["code"].isin(on_list["value"].unique())].assign(
        hatched=lambda found: member(found["cluster_id"], several)
    )
    counts = count_pairs(pairs, pairs["hatched"].to_numpy())
    counts["hatched"] = counts["flagged"]
    counts["solid"] = counts["total"] - counts["hatched"]
    return CountryOnly(
        counts=counts[["code", "domain", "solid", "hatched"]],
        outside=outside,
        several=int(pairs.loc[pairs["hatched"], "cluster_id"].nunique()),
        no_point=count_by_country(on_list)[["code", "events"]],
    )


def domain_hover(domain: str, country: str, solid: int, hatched: int) -> str:
    """The hover text of one domain in one country: its count and its split."""
    total = solid + hatched
    return ngettext(
        "%(domain)s<br>%(total)s incident: %(solid)s name only %(country)s, "
        "%(hatched)s also name other countries",
        "%(domain)s<br>%(total)s incidents: %(solid)s name only %(country)s, "
        "%(hatched)s also name other countries",
        total,
        domain=domain,
        total=formats.number(total),
        solid=formats.number(solid),
        country=country,
        hatched=formats.number(hatched),
    )


def country_hover(country: str, events: int, no_point: int) -> str:
    """The hover text of one country on the countries map: both of its counts.

    Args:
        country: The name of the country.
        events: All the incidents of the country, with or without a point.
        no_point: The incidents of the country with no point, each one once.
    """
    return gettext(
        "%(country)s<br>%(incidents)s, %(no_point)s",
        country=country,
        incidents=ngettext(
            "%(total)s incident",
            "%(total)s incidents",
            events,
            total=formats.number(events),
        ),
        no_point=gettext(
            "%(count)s with no point on the map", count=formats.number(no_point)
        ),
    )


def with_no_point(by_country: pd.DataFrame, bars: CountryOnly) -> pd.DataFrame:
    """`Shown.by_country` with `no_point`, the incidents with no point of each country.

    A country that has no incident with no point gets 0, a count of the selection.
    """
    found = bars.no_point.set_index("code")["events"]
    return by_country.assign(
        no_point=by_country["code"].map(found).fillna(0).astype(int)
    )


BARS_SHOWN = 15


def sort_by_name(
    frame: pd.DataFrame, by: list[str], ascending: list[bool]
) -> pd.DataFrame:
    """Sort a frame by columns, putting the text columns in name order.

    A text column is compared by `formats.sort_key`, so that accents and case do
    not move a name ("Estonie", "\u00c9tat de la Cit\u00e9 du Vatican", "Finlande"). A
    number column keeps its order, and equal rows keep the order they had.
    """

    def key(column: pd.Series) -> pd.Series:
        if pd.api.types.is_numeric_dtype(column):
            return column
        return column.map(formats.sort_key)

    return frame.sort_values(by, ascending=ascending, kind="stable", key=key)


def country_bars(counts: pd.DataFrame, limit: int | None = None) -> pd.DataFrame:
    """The counts of the bars of the incidents in a country only, in the order of the bars.

    The chart, the table under it and the caption take their counts from here,
    so they cannot differ.

    Args:
        counts: `CountryOnly.counts`.
        limit: The number of countries to keep, the ones with the most incidents.
            None keeps every country.

    Returns:
        The lines of `counts` with `country` (its name), `count` (the solid plus
        the hatched count of the country in the domain) and `total` (the count of
        the country in all domains). The countries come with the largest total
        first and, for one total, in name order; the lines of a country come
        together.
    """
    bars = counts.assign(
        country=counts["code"].map(country_name),
        count=counts["solid"] + counts["hatched"],
    )
    bars["total"] = bars.groupby("code")["count"].transform("sum")
    bars = sort_by_name(
        bars, ["total", "country", "domain"], ascending=[False, True, True]
    )
    kept = bars["code"].drop_duplicates()
    if limit is not None:
        kept = kept.head(limit)
    return bars[bars["code"].isin(kept)].reset_index(drop=True)


def domain_pivot(counts: pd.DataFrame, value: str, codes: pd.Series) -> pd.DataFrame:
    """Lay out the counts of each country in each domain, one row for each country.

    The chart of the countries and the tables behind the bars read the counts
    from this layout, so they agree.

    Args:
        counts: One line for each country and domain, with `code`, `domain` and
            the column `value`.
        value: The name of the column that holds the count.
        codes: The countries to keep, as a series of codes, in the order of the rows.

    Returns:
        One row for each code of `codes` and one column for each domain of
        `counts`. A country with no incident in a domain has a missing cell.
    """
    return counts.pivot(index="code", columns="domain", values=value).reindex(codes)


def add_domain_columns(
    table: pd.DataFrame, by_domain: pd.DataFrame, domains: Sequence[str]
) -> None:
    """Add one count column to a table for each domain that has a count.

    Args:
        table: The table to extend, in the order of the rows of `by_domain`.
        by_domain: The result of `domain_pivot`.
        domains: The domains in the order of the columns. A domain with no count
            in `by_domain` has no column.
    """
    for domain in domains:
        if domain in by_domain and by_domain[domain].notna().any():
            table[domain] = by_domain[domain].astype("Int64").to_numpy()


def bars_table(
    bars: pd.DataFrame, domains: Sequence[str], by_country: pd.DataFrame
) -> pd.DataFrame:
    """The table of the counts of the bars: one row for each bar, in the same order.

    Args:
        bars: The result of `country_bars`.
        domains: The domains in the order of the legend. A domain with no line in
            `bars` has no column.
        by_country: `Shown.by_country`, the incidents of each country, with or
            without a point, as the countries map counts them.

    Returns:
        The columns Country, All incidents (all the incidents of the country),
        No point, all domains (the total of the bar), then one for each domain
        of `bars`. A country with no incident in a domain has a missing cell.
    """
    rows = bars.drop_duplicates("code")
    by_domain = domain_pivot(bars, "count", rows["code"])
    all_incidents = (
        by_country.set_index("code")["events"].reindex(rows["code"]).astype("Int64")
    )
    table = pd.DataFrame(
        {
            gettext("Country"): rows["country"].to_numpy(),
            gettext("All incidents of the country"): all_incidents.to_numpy(),
            gettext("No point, all domains"): rows["total"].to_numpy(),
        }
    )
    add_domain_columns(table, by_domain, domains)
    return table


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
    wanted = {
        QUALITY_SOURCE,
        QUALITY_RUN_AT,
        QUALITY_DOWNLOADED_AT,
        QUALITY_UPDATED_BY_SOURCE,
    }
    if quality is None or not wanted <= set(quality.columns):
        return {}
    newest = quality.sort_values(QUALITY_RUN_AT).groupby(QUALITY_SOURCE).tail(1)
    return {
        str(getattr(row, QUALITY_SOURCE)): (
            source_date(getattr(row, QUALITY_DOWNLOADED_AT)),
            source_date(getattr(row, QUALITY_UPDATED_BY_SOURCE)),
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


@dataclass(frozen=True)
class SourceStop:
    """The last day that a frozen source covers: after it, the bars leave it out."""

    source: str
    last_day: pd.Timestamp
    covers: str
    """What the date that sets `last_day` covers: "day", "month" or "year"."""

    shown: bool
    """True when `last_day` is inside the shown period."""

    reason: str
    """The `gap_reason` of the source, as the registry writes it (not translated)."""


def period_start(today: pd.Timestamp, days: int) -> pd.Timestamp:
    """The first day of the period filter, as a timestamp (see `tracker.periods`)."""
    return pd.Timestamp(periods.first_day(days, today.date()))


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
    present = set(passing["source"].to_numpy(dtype=object))
    dates = events[["source", "date", "date_precision"]]
    stops = []
    for name, reason in reasons.items():
        if not reason or name not in present:
            continue
        own = dates[dates["source"] == name]
        if own.empty:
            continue
        last, covers = source_end(own)
        if last >= today:
            continue
        shown = days is None or last >= period_start(today, days)
        stops.append(SourceStop(name, last, covers, shown, reason))
    return stops


def source_end(own: pd.DataFrame) -> tuple[pd.Timestamp, str]:
    """The last day that a source covers, and what the date that sets it covers.

    A month or a year date covers its whole span (`last_covered_days`). When rows
    of two precisions end on the same day, the widest one gives what it covers.

    Args:
        own: The events of one source, with `date` and `date_precision`, not empty.

    Returns:
        The last covered day, and "day", "month" or "year".
    """
    ends = last_covered_days(own["date"], own["date_precision"])
    last = ends.max()
    covers = max(
        own.loc[ends == last, "date_precision"].map(PRECISION_COVERS),
        key=COVERS_ORDER.index,
    )
    return last, covers


def stop_mark(last_day: pd.Timestamp, weekly: bool) -> pd.Timestamp:
    """The date between the bar of the bin that holds `last_day` and the next bar.

    Each bar is drawn centred on the first day of its bin, so the gap between two
    bars is centred on the middle of the bin.
    """
    current = last_day.to_period("W" if weekly else "M")
    start, following = current.start_time, (current + 1).start_time
    return start + (following - start) / 2


def stop_marks(
    stops: Sequence[SourceStop], weekly: bool
) -> tuple[tuple[str, pd.Timestamp], ...]:
    """The short name and the line date of each source that stops inside the period.

    Args:
        stops: The sources that stop before the end of the period.
        weekly: True for weekly bins, False for monthly bins.
    """
    return tuple(
        (SOURCE_NAMES[stop.source], stop_mark(stop.last_day, weekly))
        for stop in stops
        if stop.shown
    )


def bin_starts(dates: pd.Series, weekly: bool) -> pd.Series:
    """The first day of the week or month bin of each date of a series."""
    return cast(pd.Series, dates.dt.to_period("W" if weekly else "M").dt.start_time)


def bin_start(day: str, weekly: bool) -> pd.Timestamp | None:
    """The first day of the week or month bin that holds a date.

    Args:
        day: A date as `YYYY-MM-DD`, or an empty text when it is unknown.
        weekly: True for weekly bins (the week starts on Monday), False for monthly.

    Returns:
        The first day of the bin, or None for an empty date.
    """
    if not day:
        return None
    return pd.Timestamp(day).to_period("W" if weekly else "M").start_time


def open_bin_date(line_dates: pd.Series, data_date: str, weekly: bool) -> str:
    """The date of the data when a drawn bar is in its bin, else an empty text.

    Args:
        line_dates: The dates of the incidents that the timeline draws.
        data_date: The date of the data as `YYYY-MM-DD`, or an empty text.
        weekly: True for weekly bins, False for monthly bins.
    """
    start = bin_start(data_date, weekly)
    if start is None:
        return ""
    return data_date if bool((bin_starts(line_dates, weekly) == start).any()) else ""


def first_covered_day(dates: pd.Series, today: pd.Timestamp, days: int | None) -> str:
    """The first day that the selected sources and the period both cover.

    It is the later of the first day of the period (none for all time) and the
    first date on or after `SCOPE_START` over every row of the selected
    sources, whatever the other filters are: a filter on a domain or an actor
    removes events, not days of coverage. A row before `SCOPE_START` is a
    campaign that was still active, not a day that the tracker covers. A date
    known to the month or year is stored on the first day of its span, so it is
    the first day that the row covers.

    Args:
        dates: The `date` of every row of the selected sources.
        today: The UTC day.
        days: Length of the period filter in days, None for all time.

    Returns:
        The day as `YYYY-MM-DD`, or an empty text when `dates` holds no date.
    """
    first = dates[~before_scope(dates)].min()
    if pd.isna(first):
        return ""
    if days is not None:
        first = max(first, period_start(today, days))
    return str(first.strftime(DAY_FORMAT))


def partial_first_bin_date(line_dates: pd.Series, first_day: str, weekly: bool) -> str:
    """The first covered day when a drawn bar is in a bin that starts before it.

    Args:
        line_dates: The dates of the incidents that the timeline draws.
        first_day: The first covered day as `YYYY-MM-DD`, or an empty text.
        weekly: True for weekly bins, False for monthly bins.
    """
    start = bin_start(first_day, weekly)
    if start is None or start == pd.Timestamp(first_day):
        return ""
    return first_day if bool((bin_starts(line_dates, weekly) == start).any()) else ""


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
    return counts


def country_domain_pairs(rows: pd.DataFrame) -> pd.DataFrame:
    """List the countries and domains of each incident, as its rows pair them.

    One row gives its countries and its domain together, so a country gets only
    the domains of the rows that name it: an incident that two sources record
    with different countries and domains does not give a country the domain of
    the other source. A row with no domain, or a country code that is empty,
    gives no pair.

    Args:
        rows: The passing rows, with `cluster_id`, `country_codes` (lists) and
            `domain_label`.

    Returns:
        One line for each incident, country code and domain, with `cluster_id`,
        `code` and `domain`.
    """
    long = rows[["cluster_id", "country_codes", "domain_label"]].rename(
        columns={"country_codes": "code", "domain_label": "domain"}
    )
    long = explode_lists(long, "code")
    code = long["code"].to_numpy(dtype=object)
    domain = long["domain"].to_numpy(dtype=object)
    long = long[pd.notna(code) & (code != "") & pd.notna(domain) & (domain != "")]
    return first_of_each(long, ["cluster_id", "code", "domain"])


def count_by_country_domain(rows: pd.DataFrame) -> pd.DataFrame:
    """Incidents of each country in each domain, from the rows that pass the filters.

    The pairs come from `country_domain_pairs`. An incident counts once in each
    of its countries and once in each domain that a row naming the country
    gives it, so the counts of one country can add up to more than its
    incidents.

    Args:
        rows: The passing rows, as for `country_domain_pairs`.

    Returns:
        One line for each country and domain with an incident, with `code`,
        `domain` and `events`. The frame has no line when no row names a country.
    """
    counts = count_pairs(country_domain_pairs(rows))
    return counts.rename(columns={"total": "events"})[["code", "domain", "events"]]


def count_pairs(pairs: pd.DataFrame, flagged: np.ndarray | None = None) -> pd.DataFrame:
    """Count the rows of each `code` and `domain`, sorted by code, then domain.

    It gives the counts of `pairs.groupby(["code", "domain"])`, which is slow on
    columns of Arrow strings (about 3 ms on the pairs of the 1841 events).

    Args:
        pairs: Lines with `code` and `domain` columns.
        flagged: One boolean for each line, or None.

    Returns:
        One line for each code and domain, with `total` (the number of lines) and
        `flagged` (the number of lines whose flag is true, 0 when `flagged` is None).
    """
    codes, countries = factorize_all(pairs["code"].to_numpy(dtype=object), sort=True)
    domain_codes, domains = factorize_all(
        pairs["domain"].to_numpy(dtype=object), sort=True
    )
    groups, place, total = np.unique(
        codes * len(domains) + domain_codes, return_inverse=True, return_counts=True
    )
    weights = None if flagged is None else flagged.astype(float)
    flags = np.bincount(place, weights=weights, minlength=len(groups))
    return pd.DataFrame(
        {
            "code": pd.Series(
                countries[groups // len(domains)], dtype=pairs["code"].dtype
            ),
            "domain": pd.Series(
                domains[groups % len(domains)], dtype=pairs["domain"].dtype
            ),
            "total": total,
            "flagged": flags.astype(int) if weights is not None else 0,
        }
    )


def covered_first(dates: pd.Series) -> pd.Timestamp:
    """The first date on or after the start of the scope, or the first date when none is.

    A source can hold a row before `SCOPE_START` (a campaign that was still
    active): the tracker does not cover the years before, so the span of the
    source does not start there.
    """
    inside = dates[~before_scope(dates)]
    return pd.Timestamp(inside.min() if len(inside) else dates.min())


def span_texts(own: pd.DataFrame) -> tuple[str, str]:
    """The texts of the first and the newest date of the rows of one source.

    From takes the finest precision of the rows at the first date, because a row
    of a finer precision at that date shows that the source gives that day. To
    takes the coarsest precision of the rows at the newest date, because a month
    or year row there covers the days after it, as `source_stops` reads it. The
    order of the precisions is that of `DATE_PRECISIONS`.

    Args:
        own: The prepared events of one source, not empty.
    """
    first, last = covered_first(own["date"]), own["date"].max()
    finest = min(
        own.loc[own["date"] == first, "date_precision"], key=DATE_PRECISIONS.index
    )
    coarsest = max(
        own.loc[own["date"] == last, "date_precision"], key=DATE_PRECISIONS.index
    )
    return date_text(first, finest), date_text(last, coarsest)


SOURCES_LABELS = {
    "Short name": lazy_gettext("Short name"),
    "Source": lazy_gettext("Source"),
    "Update": lazy_gettext("Update"),
    "Rows": lazy_gettext("Rows"),
    "Downloaded": lazy_gettext("Downloaded"),
    "Updated by source": lazy_gettext("Updated by source"),
    "From text": lazy_gettext("From"),
    "To text": lazy_gettext("To"),
    "Licence": lazy_gettext("Licence"),
    "Link": lazy_gettext("Link"),
}
"""The label of each column of the Sources table that the page shows, by column name.

The columns `Key`, `From` and `To` are the registry name and the days that the page
reads (the key for the table of what each source records, the days for the coverage
chart): the page drops them and shows `From text` and `To text` in place of the days.
"""


def sources_table(
    events: pd.DataFrame,
    quality: pd.DataFrame | None,
    listed: list[str],
    context: dict[str, tuple[date, date] | None],
    sources: Mapping[str, Any],
    short_names: Mapping[str, str],
) -> pd.DataFrame:
    """One row per listed source.

    `Key` is the registry name of the source, which the page does not show.
    `From` and `To` are the first and the newest day, which the coverage chart reads.
    `From text` and `To text` are the texts that the table shows (`span_texts`). A
    context source has no event: its Rows cell is empty, and its days are those of its
    table (the text of a day), empty when its month files
    cannot be read. Rows stays a number column.

    Args:
        events: The prepared events.
        quality: The quality table of the data, or None.
        listed: The names of the sources to list, in order.
        context: The first and the newest day of each context source, or None.
        sources: The registry: each value has `title`, `refresh`, `kind`, `table`,
            `licence` and `homepage`.
        short_names: The short name of each source.
    """
    dates = latest_dates(quality)
    rows = []
    for name in listed:
        source = sources[name]
        own = events[events["source"] == name]
        if source.table == "context":
            count, (first, last) = None, context.get(name) or (None, None)
            texts = tuple(
                None if day is None else day.strftime(DAY_FORMAT)
                for day in (first, last)
            )
        else:
            count = len(own)
            first, last = covered_first(own["date"]).date(), own["date"].max().date()
            texts = span_texts(own)
        rows.append(
            {
                "Key": name,
                "Short name": short_names[name],
                "Source": source.title,
                "Update": update_mode(source),
                "Rows": count,
                "Downloaded": dates.get(name, ("", ""))[0],
                "Updated by source": dates.get(name, ("", ""))[1],
                "From": first,
                "To": last,
                "From text": texts[0],
                "To text": texts[1],
                "Licence": gettext(source.licence),
                "Link": source.homepage,
            }
        )
    table = pd.DataFrame(rows)
    return table.astype({"Rows": "Int64"}) if rows else table


def source_counts(
    events: pd.DataFrame, sources: Sequence[str], column: str, values: Sequence[str]
) -> pd.DataFrame:
    """The number of published rows of each source at each value of a field.

    The cells of a row add up to the count of that source in the Sources table. A
    source with no row at a value has an empty cell there, not 0, and a value that
    no source has keeps its column.

    Args:
        events: The prepared events.
        sources: The names of the sources, in the order of the result. A source with
            no row in `events`, such as a context source, gets no row.
        column: The field: a column of `events` that holds one of `values` in each row.
        values: The values of the field, in the order of the columns of the result.

    Returns:
        One row for each source, indexed by source name, with one `Int64` column
        for each value of `values`.
    """
    counts = (
        events.groupby(["source", column]).size().unstack(column, fill_value=0)
        if len(events)
        else pd.DataFrame()
    )
    held = [name for name in sources if name in counts.index]
    counts = counts.reindex(index=held, columns=list(values))
    return counts.replace(0, pd.NA).astype("Int64")


def by_short_name(table: pd.DataFrame) -> pd.DataFrame:
    """Turn an index of source names into the first column, `Short name`."""
    names = [SOURCE_NAMES[name] for name in table.index]
    named = table.reset_index(drop=True).rename_axis(columns=None)
    named.insert(0, "Short name", names)
    return named


def source_shares(
    events: pd.DataFrame, sources: Sequence[str], column: str, values: Sequence[str]
) -> pd.DataFrame:
    """The share of the published rows of each source at each value of a field.

    Args:
        events: The prepared events.
        sources: The names of the sources, in the order of the result. A source with
            no row in `events`, such as a context source, gets no row.
        column: The field: a column of `events` that holds one of `values` in each row.
        values: The values of the field, in the order of the columns of the result.

    Returns:
        The column `Short name`, then one column for each value of `values`: a
        fraction of one, 0 when no row of the source has the value. Each row adds
        up to 1.
    """
    counts = source_counts(events, sources, column, values).fillna(0).astype(float)
    return by_short_name(counts.div(counts.sum(axis=1), axis=0))


def place_precision_table(events: pd.DataFrame, sources: Sequence[str]) -> pd.DataFrame:
    """The number of published rows of each source at each level of place.

    Args:
        events: The prepared events.
        sources: The names of the sources, in the order of the result. A source with
            no row in `events`, such as a context source, gets no row.

    Returns:
        The short name of the source, then one column of counts for each value of
        `GEO_PRECISIONS`, under the labels of the page language. A level with no
        row of the source is an empty cell.
    """
    counts = source_counts(events, sources, "geo_precision", GEO_PRECISIONS)
    labels = translated(PLACE_PRECISION_LABELS)
    return by_short_name(counts).rename(
        columns={"Short name": gettext("Short name"), **labels}
    )


RECORDS_LABELS = {
    "Short name": lazy_gettext("Short name"),
    "From text": lazy_gettext("From"),
    "To text": lazy_gettext("To"),
    **DOMAIN_LABELS,
}
"""The label of each column of the table "What each source records", by column name."""


def records_table(events: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """What each event source records: its period and its row count in each domain.

    The sources are those of the Sources table that hold incidents, in its order,
    and the period is its `From text` and `To text`, so the two tables give one
    period. A context source has no domain field and gets no row.

    Args:
        events: The prepared events.
        table: The Sources table from `sources_table`.

    Returns:
        The columns of `RECORDS_LABELS`: the short name, the two period texts, then
        one `Int64` column for each value of `DOMAINS`.
    """
    held = table[table["Rows"].fillna(0) > 0]
    shown = held[["Short name", "From text", "To text"]]
    counts = source_counts(events, held["Key"].tolist(), "domain", DOMAINS)
    return pd.concat(
        [shown.reset_index(drop=True), counts.reset_index(drop=True)], axis=1
    )


def coverage_bars(table: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """The sources that have a period to draw, and the names of those that have none.

    Args:
        table: The Sources table from `sources_table`.

    Returns:
        The rows with `Short name`, `From` and `To` of the sources that have both
        dates, in the order of the table, and the short names of the sources that
        lack a date (a context source whose files cannot be read).
    """
    dated = table["From"].notna() & table["To"].notna()
    bars = table.loc[dated, ["Short name", "From", "To"]].reset_index(drop=True)
    return bars, table.loc[~dated, "Short name"].tolist()


FRESHNESS_LABELS = {
    "Short name": lazy_gettext("Short name"),
    "Rows": lazy_gettext("Rows"),
    "Added": lazy_gettext("Added"),
    "Removed": lazy_gettext("Removed"),
    "Newest event": lazy_gettext("Newest event"),
    "Last fetch": lazy_gettext("Last fetch"),
}
"""The label of each column of the freshness table, by column name."""

DEFINITIONS_LABELS = {
    "Code": lazy_gettext("Code"),
    "Label": lazy_gettext("Label"),
    "Meaning": lazy_gettext("Meaning"),
}
"""The label of each column of the definitions tables, by column name."""

FRESHNESS_COLUMNS = [
    QUALITY_SOURCE,
    QUALITY_RUN_AT,
    QUALITY_ROWS,
    QUALITY_ROWS_ADDED,
    QUALITY_ROWS_REMOVED,
    QUALITY_LATEST_EVENT_DATE,
    QUALITY_LAST_FETCH_AT,
]
"""The columns of the quality table that the freshness table reads."""


def freshness_table(
    quality: pd.DataFrame | None, listed: Sequence[str], short_names: Mapping[str, str]
) -> pd.DataFrame | None:
    """The figures of the newest quality row of each listed source.

    Args:
        quality: The quality table of the data, or None.
        listed: The names of the sources to list, in order. A source of the
            quality table that is not listed has no row.
        short_names: The short name of each source.

    Returns:
        One row per listed source that has a quality row, with `Short name`,
        `Rows`, `Added`, `Removed`, `Newest event` and `Last fetch`. None when
        the table is missing or lacks a column.
    """
    if quality is None or not set(FRESHNESS_COLUMNS) <= set(quality.columns):
        return None
    newest = quality.sort_values(QUALITY_RUN_AT).groupby(QUALITY_SOURCE).tail(1)
    newest = newest.set_index(QUALITY_SOURCE)
    rows = [
        {
            "Short name": short_names[name],
            "Rows": newest.at[name, QUALITY_ROWS],
            "Added": newest.at[name, QUALITY_ROWS_ADDED],
            "Removed": newest.at[name, QUALITY_ROWS_REMOVED],
            "Newest event": source_date(newest.at[name, QUALITY_LATEST_EVENT_DATE]),
            "Last fetch": source_date(newest.at[name, QUALITY_LAST_FETCH_AT]),
        }
        for name in listed
        if name in newest.index
    ]
    table = pd.DataFrame(rows, columns=list(FRESHNESS_LABELS))
    return table.astype({"Rows": "Int64", "Added": "Int64", "Removed": "Int64"})


@dataclass(frozen=True)
class FieldDefinitions:
    """The definitions of the values of one published column.

    `column` is the name of the column in the data and `heading` its name in the
    language of the session. `table` holds one row for each value, in the order of
    the schema, with the columns Code, Label and Meaning.
    """

    column: str
    heading: str
    table: pd.DataFrame


def definitions_tables() -> list[FieldDefinitions]:
    """The code, label and meaning of each domain, attribution and event status.

    The meaning of a domain lists its categories, from `CATEGORY_DOMAINS`.

    Returns:
        One item for `DOMAINS`, one for `ATTRIBUTIONS` and one for
        `EVENT_STATUSES`, in that order.
    """
    categories = translated(CATEGORY_LABELS)
    domain_meanings = {
        domain: gettext(
            "Categories: %(names)s.",
            names=", ".join(
                categories[c] for c in CATEGORIES if CATEGORY_DOMAINS[c] == domain
            ),
        )
        for domain in DOMAINS
    }
    fields = [
        (
            "domain",
            str(FIELD_LABELS["domain"]),
            DOMAINS,
            DOMAIN_LABELS,
            domain_meanings,
        ),
        (
            "attribution",
            str(FIELD_LABELS["attribution"]),
            ATTRIBUTIONS,
            ATTRIBUTION_LABELS,
            translated(ATTRIBUTION_MEANINGS),
        ),
        (
            "event_status",
            gettext("Event status"),
            EVENT_STATUSES,
            EVENT_STATUS_LABELS,
            translated(EVENT_STATUS_MEANINGS),
        ),
    ]
    return [
        FieldDefinitions(
            column,
            heading,
            pd.DataFrame(
                [(code, str(labels[code]), meanings[code]) for code in codes],
                columns=list(DEFINITIONS_LABELS),
            ),
        )
        for column, heading, codes, labels, meanings in fields
    ]


def recent_counts(passing: pd.DataFrame, today: pd.Timestamp) -> tuple[int, int]:
    """The incidents of the last 30 days and of the 30 days before.

    The rows are those of the selected sources that publish with no delay, scoped
    on these sources alone (`scope_rows`), so each incident has the `line_date`
    that the Incidents page gives it when its Sources filter holds these sources:
    a source that publishes with a delay is left out, because its recent days are
    not yet complete. An incident counts once, on its `line_date`.

    Args:
        passing: The rows of the sources with no delay that pass every filter
            except the period.
        today: The UTC day.

    Returns:
        The count of the days after `today` minus 30, then the count of the 30
        days before those.
    """
    line_dates = passing[["cluster_id", "line_date"]].drop_duplicates("cluster_id")[
        "line_date"
    ]
    last_30 = (line_dates > today - pd.Timedelta(days=30)).sum()
    previous_30 = (
        (line_dates > today - pd.Timedelta(days=60))
        & (line_dates <= today - pd.Timedelta(days=30))
    ).sum()
    return int(last_30), int(previous_30)


def month_dated_in_windows(passing: pd.DataFrame, today: pd.Timestamp) -> bool:
    """Tell if an incident of the "last 30 days" figure has a date known to the month or year.

    Such an incident is dated the 1st of the month or 1 January, so it counts in
    a window only if that date falls inside it. The test takes the incidents that
    the figure keeps whose month or year reaches the two windows. A
    `date_precision` of `approximate` is a day.

    Args:
        passing: The rows of the sources with no delay that pass every filter
            except the period, as for `recent_counts`.
        today: The UTC day.
    """
    kept = passing[["cluster_id", "line_date", "line_precision"]].drop_duplicates(
        "cluster_id"
    )
    dates = kept["line_date"]
    ends = last_covered_days(dates, kept["line_precision"])
    coarse = kept["line_precision"].isin(COARSE_PRECISIONS)
    return bool((coarse & (ends > today - pd.Timedelta(days=60))).any())


def last_fetch(quality: pd.DataFrame | None) -> str:
    """The time of the newest successful fetch of any source, as `source_date` shows it.

    Args:
        quality: The quality table of the data, or None.

    Returns:
        An empty text when the table is missing, lacks the columns, or holds no
        fetch time.
    """
    if quality is None or not {
        QUALITY_SOURCE,
        QUALITY_RUN_AT,
        QUALITY_LAST_FETCH_AT,
    } <= set(quality.columns):
        return ""
    newest = quality.sort_values(QUALITY_RUN_AT).groupby(QUALITY_SOURCE).tail(1)
    fetched = pd.to_datetime(newest[QUALITY_LAST_FETCH_AT], utc=True, errors="coerce")
    latest = fetched.max()
    return "" if pd.isna(latest) else source_date(latest)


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
    by_country_domain: pd.DataFrame
    outside: pd.DataFrame
    official: dict[str, int]
    official_count: int
    delayed_names: list[str]
    link_sources: list[str]
    no_delay_sources: list[str]
    """The selected sources that publish with no delay: the sources of the figure "Last 30 days"."""

    last_30: int
    previous_30: int
    last_30_month_dated: bool
    """True when the "last 30 days" figure counts an incident dated to the month or year."""

    first_day: str
    """The first covered day as `YYYY-MM-DD`, from `first_covered_day`."""

    bars: CountryOnly


@dataclass(frozen=True)
class DomainEnd:
    """Domains that no source records after one date: the end of their last source."""

    last_day: pd.Timestamp
    covers: str
    """What the date that sets `last_day` covers: "day", "month" or "year"."""

    domains: tuple[str, ...]
    """The codes of the domains, in the order of `DOMAINS`."""


@dataclass(frozen=True)
class DomainNote:
    """The facts of the sentence by the domain chart: where cyber comes from, and what ends."""

    cyber: tuple[str, ...]
    """The sources with a cyber row among the rows of the note, in the source order."""

    cyber_only: tuple[str, ...]
    """The sources of `cyber` whose published rows are all cyber."""

    ends: tuple[DomainEnd, ...]
    """The domains that only frozen snapshots record, in date order."""


def domain_note(
    events: pd.DataFrame,
    passing: pd.DataFrame,
    *,
    order: Sequence[str],
    kinds: Mapping[str, str],
    today: pd.Timestamp,
) -> DomainNote | None:
    """Find what a reader of the domain chart must know about source coverage.

    The rows in `passing` (the rows of the selected sources that pass every filter
    except the period) decide which sources and domains are named. The rows of
    `events` decide what a source records, the end of a source and which sources
    record a domain, whatever the filters are, through `source_counts`, as
    the table of what each source records reads them.

    A domain is in `ends` when each source that records it is a frozen snapshot
    (`kind` "static") and the end of the latest of them is before `today`.

    Args:
        events: Every published event, with a `date` column of timestamps.
        passing: The result of `passing_rows`.
        order: The sources that the data holds, in the source order.
        kinds: The `kind` of each source of the registry.
        today: The UTC day.

    Returns:
        The facts, or None when there is none to state.
    """
    recorded = source_counts(events, order, "domain", DOMAINS).notna()
    in_cyber = set(passing.loc[passing["domain"] == "cyber", "source"])
    cyber = tuple(name for name in order if name in in_cyber)
    cyber_only = tuple(name for name in cyber if recorded.loc[name].sum() == 1)
    present = set(passing["domain"])
    groups: dict[tuple[pd.Timestamp, str], list[str]] = {}
    for domain in DOMAINS:
        recording = recorded.index[recorded[domain]]
        if (
            domain not in present
            or recording.empty
            or any(kinds[name] != "static" for name in recording)
        ):
            continue
        ends = [source_end(events[events["source"] == name]) for name in recording]
        last = max(day for day, _ in ends)
        if last >= today:
            continue
        covers = max((c for day, c in ends if day == last), key=COVERS_ORDER.index)
        groups.setdefault((last, covers), []).append(domain)
    ends_by_date = tuple(
        DomainEnd(last, covers, tuple(domains))
        for (last, covers), domains in sorted(
            groups.items(),
            key=lambda item: (item[0][0], COVERS_ORDER.index(item[0][1])),
        )
    )
    if not cyber and not ends_by_date:
        return None
    return DomainNote(cyber, cyber_only, ends_by_date)


@dataclass(frozen=True)
class Tables:
    """What the page shows for one filter state: shared by the sessions, read only."""

    month_sources: pd.DataFrame
    stops: list[SourceStop]
    shown: Shown | None
    domain_note: DomainNote | None


def source_links(
    listed: pd.DataFrame, link_sources: Sequence[str]
) -> dict[str, dict[str, str]]:
    """Give the URL of each incident in each wanted source.

    A source with a row for the incident gives the URL of its first row, which can
    be empty; the detail panel links its other rows. A source with no row for the
    incident has no entry for it: this is how the sources of an incident are told from
    the `link_<source>` columns, which hold "" for both a missing row and an empty URL.

    Args:
        listed: The rows in scope of the incidents.
        link_sources: The sources to give, each with a mapping even when it has no row.

    Returns:
        For each wanted source, the URL of each `cluster_id`.
    """
    wanted = set(link_sources)
    links: dict[str, dict[str, str]] = {name: {} for name in link_sources}
    for cluster, source, url in zip(
        listed["cluster_id"].to_numpy(dtype=object),
        listed["source"].to_numpy(dtype=object),
        listed["url"].to_numpy(dtype=object),
        strict=True,
    ):
        if source in wanted:
            links[source].setdefault(cluster, url)
    return links


def add_link_columns(
    lines: pd.DataFrame, listed: pd.DataFrame, link_sources: Sequence[str]
) -> None:
    """Add to `lines` one `link_<source>` column with the URL of each incident.

    Args:
        lines: The incident lines, changed in place.
        listed: The rows in scope of the incidents in `lines`.
        link_sources: The sources that get a column.
    """
    links = source_links(listed, link_sources)
    for name in link_sources:
        lines[f"link_{name}"] = [
            links[name].get(c, "") for c in lines["cluster_id"].to_numpy(dtype=object)
        ]


LATEST_COUNT = 5
"""The number of incidents in the block of the latest incidents, on the Overview and on the static front page."""


def latest_lines(shown: Shown) -> pd.DataFrame:
    """The lines of the latest incidents: the first of the lines, newest first.

    Args:
        shown: The tables of the filter state.
    """
    return shown.lines.head(LATEST_COUNT)


def registry_tables(
    events: pd.DataFrame, today: pd.Timestamp, filters: Filters, order: Sequence[str]
) -> Tables:
    """Compute the tables of the page with the names and gap reasons of the registry.

    The dashboard and the static front page both build their tables here, so a
    source with a gap is treated in the same way.

    Args:
        events: The prepared events of the revision.
        today: The UTC day.
        filters: The values of the filters.
        order: The sources that the data holds, first in the source order first.
    """
    return build_tables(
        events,
        today,
        filters,
        order,
        short_names=SOURCE_NAMES,
        gap_reasons={name: source.gap_reason for name, source in SOURCES.items()},
        kinds={name: source.kind for name, source in SOURCES.items()},
    )


def build_tables(
    events: pd.DataFrame,
    today: pd.Timestamp,
    filters: Filters,
    order: Sequence[str],
    *,
    short_names: Mapping[str, str],
    gap_reasons: Mapping[str, str],
    kinds: Mapping[str, str],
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
        gap_reasons: The reason of each source that has a gap at its end, empty
            for a source with no gap. A source with a reason publishes with a delay
            or no more.
        kinds: The `kind` of each source: "static" for a frozen snapshot.

    Returns:
        The tables, with `shown` None when no event passes.
    """
    scope = scope_rows(events, sources=filters.sources, order=order)

    def passing_in(rows: pd.DataFrame) -> pd.DataFrame:
        return passing_rows(
            rows,
            domains=filters.domains,
            categories=filters.categories,
            statuses=filters.statuses,
            attributions=filters.attributions,
            actors=filters.actors,
            countries=filters.countries,
        )

    passing = passing_in(scope)
    selected = [name for name in order if name in filters.sources]
    no_delay = [name for name in selected if not gap_reasons[name]]
    timely = (
        passing
        if no_delay == selected
        else passing_in(
            scope_rows(events[TIMELY_COLUMNS], sources=no_delay, order=order)
        )
    )
    first_rows = scope[["cluster_id", "source", "date_precision", "is_line"]][
        scope["is_line"] & member(scope["cluster_id"], passing["cluster_id"])
    ]
    month_sources = (
        first_rows[["source", "date_precision"]]
        .rename(columns={"source": "line_source"})
        .drop_duplicates()
    )
    stops = source_stops(
        events,
        passing,
        reasons={name: gap_reasons[name] for name in order},
        today=today,
        days=filters.days,
    )
    note = domain_note(events, passing, order=order, kinds=kinds, today=today)
    rows = (
        passing
        if filters.days is None
        else passing[passing["line_date"] >= period_start(today, filters.days)]
    )
    if rows.empty:
        return Tables(month_sources, stops, None, note)
    listed = scope[member(scope["cluster_id"], rows["cluster_id"])]
    lines = incident_lines(
        scope, rows, fields=LINE_FIELDS, names=short_names, listed=listed
    ).sort_values("date", ascending=False, kind="stable")
    add_link_columns(lines, listed, selected)
    in_list, outside = split_by_scope(
        memberships(rows, "country_codes"), filters.countries
    )
    last_30, previous_30 = recent_counts(timely, today)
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
        by_country_domain=count_by_country_domain(rows),
        outside=outside,
        official=official_by_actor(rows),
        official_count=int(
            rows.loc[rows["attribution"] == "official", "cluster_id"].nunique()
        ),
        delayed_names=[short_names[name] for name in selected if gap_reasons[name]],
        link_sources=selected,
        no_delay_sources=no_delay,
        last_30=last_30,
        previous_30=previous_30,
        last_30_month_dated=month_dated_in_windows(timely, today),
        first_day=first_covered_day(scope["date"], today, filters.days),
        bars=country_only(rows, lines, filters.countries),
    )
    return Tables(month_sources, stops, shown, note)
