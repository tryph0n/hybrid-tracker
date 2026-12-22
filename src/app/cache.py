"""Cached functions of the page: one definition, so each page reads the same cache.

The sessions share each cache, and a cached value can hold text in a language
(the label columns of the events and the tables, the texts of a figure). Each
such function takes the language as an argument, which makes it part of the key
(`StateKey` holds it for the values of a filter state): a session reads only the
copy in its own language. The body of each such function runs inside `in_language`,
which sets the language of the body from that argument, so the entry holds the
text of its key whatever thread fills it: a session, or code with no session.
The language ends with the body.

The values that a page derives from its tables (the Actors counts, the split and
the places of the Where section) are cached for each filter state. A page gets
the key of its filter state once, with `state_key`, and gives it to the tables and
to each derived value: the key holds the UTC day, so a run that crosses midnight
must not read the day again for each value.
"""

import functools
import inspect
from collections.abc import Callable
from datetime import date
from typing import NamedTuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.language import LANGUAGES, session_language
from tracker import clock
from tracker.display import charts, i18n
from tracker.display.actors import (
    Counts,
    StateLevel,
    no_state_named,
    state_level,
    state_panels,
    top_states,
)
from tracker.display.hub import (
    Published,
    configured_revision,
    load_published,
    snapshot_dir,
)
from tracker.display.views import (
    CoordinateCoverage,
    Filters,
    Place,
    Tables,
    WhereSplit,
    build_tables,
    coordinate_coverage,
    places,
    prepare_events,
    published_sources,
    shown_name,
    where_split,
)
from tracker.sources import SOURCES

# Figures that the sessions share, keyed by all their inputs: the cache is bounded
# because the host has 512 MB.
FIGURE_CACHE_ENTRIES = 64

# Tables that the sessions share, one for each filter state and language: bounded
# for the same reason.
TABLE_CACHE_ENTRIES = 32

# The raw read of the Hub: the configured revision is one value for the process, so
# one entry. The same key replaces its entry after the ttl, so none stays as well.
READ_CACHE_ENTRIES = 1

# The prepared events, one for each commit and language: the commit that the read
# gives changes once a day, so the old and the new commit are both there for a time.
PREPARED_CACHE_ENTRIES = 2 * len(LANGUAGES)

# What a page derives from the tables of one filter state and language: the table
# of states, the split of the lines, the sources with coordinates. One entry is
# at most about 8 KB, so the bound is the one of the tables that they come from.
STATE_VALUE_CACHE_ENTRIES = TABLE_CACHE_ENTRIES

# The counts of the incidents of one state and level: their domain memberships and
# their counts by country and by country and domain. On the published data
# (1,841 events) the largest entry (Russia, level assessed, 638 incidents) takes
# about 66 KB of allocated memory, as traced when it is built. A visit opens
# a few states at three levels each and changes the filters a few times, so about
# 60 entries; 128 leave room for more, and stay under 9 MB when full.
STATE_LEVEL_CACHE_ENTRIES = 128

# The incidents with no state named, one entry for each filter state and language:
# about 200 KB of process memory on the published data, so 32 entries are about 6 MB.
NO_STATE_CACHE_ENTRIES = TABLE_CACHE_ENTRIES

# The places with several incidents of the list under the map. Each place holds its
# own small frame, so one entry takes about 1.5 MB of process memory on the published
# data (57 places): 8 entries stay near 12 MB on a host of 512 MB.
PLACES_CACHE_ENTRIES = 8

SOURCE_NAMES = {name: source.short_name for name, source in SOURCES.items()}
SHOWN_NAMES = {
    name: shown_name(source.short_name, source.title)
    for name, source in SOURCES.items()
}


def in_language[**P, R](func: Callable[P, R]) -> Callable[P, R]:
    """Run a cached body in the language of its `language` or `key` argument.

    Put it under the cache decorator. The language of the body comes from the
    argument `language`, else from `key.language` (a `StateKey`), never from the
    session, and it ends with the body, also when the body raises.
    """
    signature = inspect.signature(func)

    @functools.wraps(func)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        bound = signature.bind(*args, **kwargs).arguments
        language = bound["language"] if "language" in bound else bound["key"].language
        with i18n.language_of(language):
            return func(*args, **kwargs)

    return run


class LastGoodRead:
    """The last good read of the Hub of this process, with its revision."""

    def __init__(self) -> None:
        self.read: tuple[str, Published] | None = None

    def keep(self, revision: str, published: Published) -> None:
        """Hold a read as the last good one, unless it is a failed read."""
        if not published.failure:
            self.read = (revision, published)

    def of(self, revision: str) -> Published | None:
        """Return the last good read of `revision`, or None."""
        read = self.read
        return read[1] if read is not None and read[0] == revision else None


@st.cache_resource(max_entries=1)
def last_good_read() -> LastGoodRead:
    """Hold the one good read of the process, outside the hourly entry of `read_hub`.

    The entry of `read_hub` is replaced by a failed read, and Streamlit drops it
    at twice its ttl, so the last good read lives here: no ttl, one entry, shared
    by the refresh thread (which has no session) and the sessions.
    """
    return LastGoodRead()


@st.cache_resource(ttl="1h", max_entries=READ_CACHE_ENTRIES, refresh_mode="background")
def read_hub(revision: str) -> Published:
    """Read the published data at a revision: the Hub is read once an hour.

    After the hour, a session gets the data that the process has at once, and a
    thread reads the Hub again and replaces it in the same entry. A read that
    fails on the Hub does not raise, because Streamlit would hard-expire the old
    entry at twice the ttl. It gives the data of the last good read of this
    revision (the same events object, with the cause of the failure), else the
    bundled snapshot, with its notice. A failed read never replaces the last good
    read; the next good read does. The refresh runs in a thread with no
    session, so the read holds no text in a language and takes nothing from the
    session: all the languages share it. The value is shared by the sessions and by the
    preparation of every language: nothing may change it, and `prepared_events`
    works on a copy.

    Args:
        revision: The configured revision to read.

    Returns:
        The raw events, the revision read and its date, the quality table, the
        table of the threat groups, the first and the newest day of each context
        source, and whether the bundled snapshot was used and why (see
        `tracker.display.hub.Published`).
    """
    held = last_good_read()
    published = load_published(revision, snapshot_dir(), held.of(revision))
    held.keep(revision, published)
    return published


@st.cache_resource(max_entries=PREPARED_CACHE_ENTRIES)
@in_language
def prepared_events(_events: pd.DataFrame, commit: str, language: str) -> pd.DataFrame:
    """Prepare the events of one commit for one language, shared by the sessions.

    The label columns are in `language`, so the cache holds one copy for each
    commit and language. The key is the commit and the language: `_events` is
    `Published.events` of that commit, which is not hashed. The quality table and
    the context days are not in the value, so a read that lacks them at a commit
    and a later read that has them share this entry. Nothing may change the value:
    the sessions share it.

    Args:
        _events: The raw events of the read, which this function does not change.
        commit: The revision that the read gave.
        language: The language of the label columns.

    Returns:
        The events with the dates as timestamps and the columns of
        `tracker.display.views.prepare_events`.
    """
    events = _events.assign(
        date=pd.to_datetime(_events["date"]),
        end_date=pd.to_datetime(_events["end_date"]),
    )
    if "drone_presence" not in events:
        events["drone_presence"] = None
    return prepare_events(events)


figure_cache = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)


@figure_cache
@in_language
def timeline_chart(
    in_domain: pd.DataFrame,
    theme: charts.Theme,
    weekly: bool,
    marks: tuple[tuple[str, pd.Timestamp], ...],
    data_date: str,
    language: str,
    bins: tuple[pd.Timestamp, pd.Timestamp] | None = None,
) -> go.Figure:
    """Cache `charts.timeline_chart` for each date of the data, range and language."""
    return charts.timeline_chart(in_domain, theme, weekly, marks, data_date, bins)


@figure_cache
@in_language
def domain_mix_chart(
    in_domain: pd.DataFrame, theme: charts.Theme, language: str
) -> go.Figure:
    """Cache `charts.domain_mix_chart` for each theme and language."""
    return charts.domain_mix_chart(in_domain, theme)


@figure_cache
@in_language
def country_domain_chart(
    by_country_domain: pd.DataFrame,
    by_country: pd.DataFrame,
    theme: charts.Theme,
    top: int,
    language: str,
) -> go.Figure:
    """Cache `charts.country_domain_chart` for each theme and language."""
    return charts.country_domain_chart(by_country_domain, by_country, theme, top)


@figure_cache
def coverage_chart(bars: pd.DataFrame) -> go.Figure:
    """Cache `charts.coverage_chart`: its text is the names of the sources."""
    return charts.coverage_chart(bars)


@figure_cache
@in_language
def points_map(
    located: pd.DataFrame,
    in_domain: pd.DataFrame,
    theme: charts.Theme,
    style_url: str,
    number_font: str,
    language: str,
) -> go.Figure:
    """Cache `charts.points_map` for each theme, style URL and language."""
    return charts.points_map(located, in_domain, theme, style_url, number_font)


@figure_cache
@in_language
def countries_map(
    counts: pd.DataFrame, theme: charts.Theme, url: str, language: str
) -> go.Figure:
    """Cache `charts.countries_map` for each language."""
    return charts.countries_map(counts, theme, url)


@figure_cache
@in_language
def country_only_chart(
    counts: pd.DataFrame, theme: charts.Theme, limit: int, language: str
) -> go.Figure:
    """Cache `charts.country_only_chart` for each number of countries and language."""
    return charts.country_only_chart(counts, theme, limit)


@st.cache_resource(max_entries=TABLE_CACHE_ENTRIES, show_spinner=False)
@in_language
def filtered_tables(
    _events: pd.DataFrame,
    revision: str,
    today: pd.Timestamp,
    filters: Filters,
    order: list[str],
    language: str,
) -> Tables:
    """Compute the tables of the page for one filter state, shared by the sessions.

    The cache key is the data revision, the day, the filters, the order and the
    language: `_events` is the table of `prepared_events`, so it is
    not hashed, and its label columns, which the tables copy, are in `language`.

    Args:
        _events: The prepared events of the revision.
        revision: The data revision.
        today: The UTC day.
        filters: The values of the filters.
        order: The sources that the data holds, first in the source order first.
        language: The language of the texts of the tables.

    Returns:
        The tables, from `build_tables`.
    """
    return build_tables(
        _events,
        today,
        filters,
        order,
        short_names=SOURCE_NAMES,
        gap_reasons={name: source.gap_reason for name, source in SOURCES.items()},
    )


class StateKey(NamedTuple):
    """Every input of what a page derives from one filter state.

    A cached function that derives a value from the tables of a filter state takes
    this key, so each such value is computed once for each filter state and
    language and shared by the sessions. The tables of the state are the one
    input that the key leaves out, because they come from the key.
    """

    revision: str
    today: pd.Timestamp
    filters: Filters
    order: tuple[str, ...]
    language: str


def state_key(loaded: "Loaded", filters: Filters) -> StateKey:
    """Return the key of a filter state, as of the UTC day and the language of `loaded`.

    A page calls this once for each run and gives the key to `tables_at` and to
    the cached values, because the day is read here and nowhere else: two reads on
    both sides of midnight UTC would store the values of one day under the key of
    the next.

    Args:
        loaded: The published data, from `load`.
        filters: The values of the filters.
    """
    return StateKey(
        loaded.revision,
        clock.utc_today(),
        filters,
        tuple(loaded.published),
        loaded.language,
    )


@st.cache_resource(max_entries=STATE_VALUE_CACHE_ENTRIES, show_spinner=False)
@in_language
def state_panels_of(_rows: pd.DataFrame, key: StateKey) -> pd.DataFrame:
    """Cache `state_panels` for each filter state.

    `_rows` is `Shown.rows` of the tables of `key`, so it is not hashed. The value
    is shared by the sessions: a page reads it and never changes it.
    """
    return state_panels(_rows)


@st.cache_resource(max_entries=STATE_VALUE_CACHE_ENTRIES, show_spinner=False)
@in_language
def top_states_of(_rows: pd.DataFrame, key: StateKey) -> pd.DataFrame:
    """Cache `top_states` for each filter state, read only.

    The panels come from `state_panels_of`, so the Actors page and the Overview
    share them.
    """
    return top_states(_rows, state_panels_of(_rows, key))


@st.cache_resource(max_entries=NO_STATE_CACHE_ENTRIES, show_spinner=False)
@in_language
def no_state_named_of(_rows: pd.DataFrame, key: StateKey) -> Counts:
    """Cache `no_state_named` for each filter state, read only like the other values."""
    return no_state_named(_rows)


@st.cache_resource(max_entries=STATE_LEVEL_CACHE_ENTRIES, show_spinner=False)
@in_language
def state_level_of(
    _rows: pd.DataFrame, key: StateKey, code: str, level: str
) -> StateLevel:
    """Cache `state_level` for each filter state, state and level, read only."""
    return state_level(_rows, code, level)


@st.cache_resource(max_entries=STATE_VALUE_CACHE_ENTRIES, show_spinner=False)
@in_language
def where_split_of(_lines: pd.DataFrame, key: StateKey) -> WhereSplit:
    """Cache `where_split` for each filter state: the Overview and the Geography page share it."""
    return where_split(_lines)


@st.cache_resource(max_entries=STATE_VALUE_CACHE_ENTRIES, show_spinner=False)
@in_language
def coverage_of(_listed: pd.DataFrame, key: StateKey) -> CoordinateCoverage:
    """Cache `coordinate_coverage` for each filter state, read only."""
    return coordinate_coverage(_listed)


@st.cache_resource(max_entries=PLACES_CACHE_ENTRIES, show_spinner=False)
@in_language
def places_of(
    _located: pd.DataFrame,
    _in_domain: pd.DataFrame,
    key: StateKey,
    order: tuple[str, ...],
) -> list[Place]:
    """Cache the places with several incidents for each filter state.

    Only these places are kept, because the list under the map offers only them and
    each place holds its own frame, so the whole list takes about 5 MB of process
    memory for each filter state. `order` is the domain labels of the legend.

    The labels depend on the language only, not on the theme, so the theme is not
    in the key. The places are read only: the page lists them and never changes one.
    """
    return [place for place in places(_located, _in_domain, order) if place.count > 1]


class Loaded(NamedTuple):
    """The published data that every page reads, from `load`, in one language."""

    events: pd.DataFrame
    revision: str
    revision_date: str
    configured: str
    hub_failure: str
    from_snapshot: bool
    quality: pd.DataFrame | None
    actors: pd.DataFrame | None
    context: dict[str, tuple[date, date] | None]
    published: list[str]
    listed_sources: list[str]
    language: str


def load_in(language: str) -> Loaded:
    """Read the cached events of a language and the sources that they hold.

    Args:
        language: The language of the label columns.
    """
    configured = configured_revision()
    published = read_hub(configured)
    events = prepared_events(published.events, published.revision, language)
    return Loaded(
        events=events,
        revision=published.revision,
        revision_date=published.date,
        configured=configured,
        hub_failure=published.failure,
        from_snapshot=published.from_snapshot,
        quality=published.quality,
        actors=published.actors,
        context=published.context,
        published=published_sources(events, list(SOURCES)),
        listed_sources=published_sources(events, list(SOURCES), published.context),
        language=language,
    )


def load() -> Loaded:
    """Read the cached events in the language of the session."""
    return load_in(session_language())


def tables_at(loaded: Loaded, key: StateKey) -> Tables:
    """Return the cached tables of the filter state that `key` names."""
    return filtered_tables(
        loaded.events,
        key.revision,
        key.today,
        key.filters,
        list(key.order),
        key.language,
    )


def tables_of(loaded: Loaded, filters: Filters) -> Tables:
    """Return the cached tables of one filter state, as of the UTC day.

    A page that also reads values derived from the tables takes `state_key` once
    and calls `tables_at`, so that the tables and these values share one key.
    """
    return tables_at(loaded, state_key(loaded, filters))
