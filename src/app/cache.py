"""Cached functions of the page: one definition, so each page reads the same cache.

The sessions share each cache, and a cached value can hold text in a language
(the label columns of the events and the tables, the texts of a figure). Each
such function takes the language of the session as an argument, which makes it
part of the key: a session reads only the copy in its own language. The code of
the function reads the language from the provider of the session, which is the
same one, as the page sets the language before it reads any cache.
"""

from datetime import date
from typing import NamedTuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.language import LANGUAGES, session_language
from tracker import clock
from tracker.display import charts
from tracker.display.hub import configured_revision, load_published, snapshot_dir
from tracker.display.views import (
    Filters,
    Tables,
    build_tables,
    prepare_events,
    published_sources,
    shown_name,
)
from tracker.sources import SOURCES

# Figures that the sessions share, keyed by all their inputs: the cache is bounded
# because the host has 512 MB.
FIGURE_CACHE_ENTRIES = 64

# Tables that the sessions share, one for each filter state and language: bounded
# for the same reason.
TABLE_CACHE_ENTRIES = 32

SOURCE_NAMES = {name: source.short_name for name, source in SOURCES.items()}
SHOWN_NAMES = {
    name: shown_name(source.short_name, source.title)
    for name, source in SOURCES.items()
}


@st.cache_data(ttl="1h", max_entries=2 * len(LANGUAGES))
def load_events(
    revision: str,
    language: str,
) -> tuple[
    pd.DataFrame,
    str,
    str,
    str,
    pd.DataFrame | None,
    dict[str, tuple[date, date] | None],
]:
    """Load and prepare the published events: the Hub is read once an hour.

    The label columns are in `language`, so the cache holds one copy of the events
    for each language: at most `2 * len(LANGUAGES)` entries in all, shared by the
    revisions and the languages, on a host of 512 MB.

    Args:
        revision: The revision to read.
        language: The language of the session, which the label columns are in.

    Returns:
        The events, the revision read, its date and whether the bundled
        snapshot was used because the Hub could not be read, the quality
        table (None when it could not be read), and the first and the newest day
        of each context source (see `tracker.display.hub.Published.context`).
    """
    published = load_published(revision, snapshot_dir())
    events = published.events
    if "drone_presence" not in events:
        events["drone_presence"] = None
    events["date"] = pd.to_datetime(events["date"])
    events["end_date"] = pd.to_datetime(events["end_date"])
    events = prepare_events(events)
    return (
        events,
        published.revision,
        published.date,
        published.failure,
        published.quality,
        published.context,
    )


figure_cache = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)


@figure_cache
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
def domain_mix_chart(
    in_domain: pd.DataFrame, theme: charts.Theme, language: str
) -> go.Figure:
    """Cache `charts.domain_mix_chart` for each theme and language."""
    return charts.domain_mix_chart(in_domain, theme)


@figure_cache
def country_domain_chart(
    in_country: pd.DataFrame,
    in_domain: pd.DataFrame,
    theme: charts.Theme,
    top: int,
    language: str,
) -> go.Figure:
    """Cache `charts.country_domain_chart` for each theme and language."""
    return charts.country_domain_chart(in_country, in_domain, theme, top)


@figure_cache
def coverage_chart(bars: pd.DataFrame) -> go.Figure:
    """Cache `charts.coverage_chart`: its text is the names of the sources."""
    return charts.coverage_chart(bars)


@figure_cache
def points_map(
    located: pd.DataFrame,
    in_domain: pd.DataFrame,
    theme: charts.Theme,
    language: str,
) -> go.Figure:
    """Cache `charts.points_map` for each theme and language."""
    return charts.points_map(located, in_domain, theme)


@figure_cache
def countries_map(
    counts: pd.DataFrame, theme: charts.Theme, url: str, language: str
) -> go.Figure:
    """Cache `charts.countries_map` for each language."""
    return charts.countries_map(counts, theme, url)


@figure_cache
def country_only_chart(
    counts: pd.DataFrame, theme: charts.Theme, language: str
) -> go.Figure:
    """Cache `charts.country_only_chart` for each language."""
    return charts.country_only_chart(counts, theme)


@st.cache_resource(max_entries=TABLE_CACHE_ENTRIES, show_spinner=False)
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
    language: `_events` is the table of `load_events(revision, language)`, so it is
    not hashed, and its label columns, which the tables copy, are in `language`.

    Args:
        _events: The prepared events of the revision.
        revision: The data revision.
        today: The UTC day.
        filters: The values of the filters.
        order: The sources that the data holds, first in the source order first.
        language: The language of the session.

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


class Loaded(NamedTuple):
    """The published data that every page reads, from `load`."""

    events: pd.DataFrame
    revision: str
    revision_date: str
    configured: str
    hub_failure: str
    quality: pd.DataFrame | None
    context: dict[str, tuple[date, date] | None]
    published: list[str]
    listed_sources: list[str]


def load() -> Loaded:
    """Read the cached events and the sources that they hold."""
    configured = configured_revision()
    events, revision, data_date, hub_failure, quality, context = load_events(
        configured, session_language()
    )
    return Loaded(
        events=events,
        revision=revision,
        revision_date=data_date,
        configured=configured,
        hub_failure=hub_failure,
        quality=quality,
        context=context,
        published=published_sources(events, list(SOURCES)),
        listed_sources=published_sources(events, list(SOURCES), context),
    )


def tables_of(loaded: Loaded, filters: Filters) -> Tables:
    """Return the cached tables of one filter state, as of the UTC day."""
    return filtered_tables(
        loaded.events,
        loaded.revision,
        clock.utc_today(),
        filters,
        loaded.published,
        session_language(),
    )
