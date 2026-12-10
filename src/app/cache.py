"""Cached functions of the page: one definition, so each page reads the same cache."""

from datetime import date

import pandas as pd
import streamlit as st

from tracker.display import charts
from tracker.display.hub import load_published, snapshot_dir
from tracker.display.views import (
    Filters,
    Tables,
    build_tables,
    prepare_events,
    shown_name,
)
from tracker.sources import SOURCES

# Figures that the sessions share, keyed by all their inputs: the cache is bounded
# because the host has 512 MB.
FIGURE_CACHE_ENTRIES = 64

# Tables that the sessions share, one for each filter state: bounded for the same reason.
TABLE_CACHE_ENTRIES = 32

SOURCE_NAMES = {name: source.short_name for name, source in SOURCES.items()}
SHOWN_NAMES = {
    name: shown_name(source.short_name, source.title)
    for name, source in SOURCES.items()
}


@st.cache_data(ttl="1h", max_entries=2)
def load_events(
    revision: str,
) -> tuple[
    pd.DataFrame,
    str,
    str,
    str,
    pd.DataFrame | None,
    dict[str, tuple[date, date] | None],
]:
    """Load and prepare the published events: the Hub is read once an hour.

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


timeline_chart = st.cache_resource(
    max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False
)(charts.timeline_chart)
points_map = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)(
    charts.points_map
)
countries_map = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)(
    charts.countries_map
)
countries_bar = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)(
    charts.countries_bar
)
country_only_chart = st.cache_resource(
    max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False
)(charts.country_only_chart)


@st.cache_resource(max_entries=TABLE_CACHE_ENTRIES, show_spinner=False)
def filtered_tables(
    _events: pd.DataFrame,
    revision: str,
    today: pd.Timestamp,
    filters: Filters,
    order: list[str],
) -> Tables:
    """Compute the tables of the page for one filter state, shared by the sessions.

    The cache key is the data revision, the day, the filters and the order:
    `_events` is the table of `load_events(revision)`, so it is not hashed.

    Args:
        _events: The prepared events of the revision.
        revision: The data revision.
        today: The UTC day.
        filters: The values of the filters.
        order: The sources that the data holds, first in the source order first.

    Returns:
        The tables, from `build_tables`.
    """
    return build_tables(
        _events,
        today,
        filters,
        order,
        short_names=SOURCE_NAMES,
        shown_names=SHOWN_NAMES,
        gap_reasons={name: source.gap_reason for name, source in SOURCES.items()},
    )
