"""The tiles and the timeline of the page."""

import streamlit as st

from app import cache
from app.blocks import CHART_CONFIG, chart_blocks, chart_note
from app.language import session_language
from tracker.display.charts import Theme
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import country_name
from tracker.display.texts import (
    COUNTRIES_HELP,
    left_out_note,
    outside_note,
    tile_helps,
    timeline_notes,
)
from tracker.display.views import (
    Filters,
    Shown,
    SourceStop,
    is_weekly,
    stop_mark,
)
from tracker.sources import SOURCES

TILE_LABELS = {
    "Incidents": lazy_gettext("Incidents"),
    "Countries": lazy_gettext("Countries"),
    "Last 30 days": lazy_gettext("Last 30 days"),
    "Officially attributed": lazy_gettext("Officially attributed"),
}
"""The shown label of each tile, by the code that `tile_helps` uses as its key."""


def render(
    shown: Shown,
    stops: list[SourceStop],
    filters: Filters,
    theme: Theme,
    stop_texts: list[str],
) -> None:
    """Draw the tiles, then the timeline with its notes.

    Args:
        shown: The tables of the filter state.
        stops: The sources that stop before the end of the period.
        filters: The filters of the sidebar.
        theme: The theme of the charts.
        stop_texts: The text of each stop.
    """
    countries_help = (
        f"{COUNTRIES_HELP} "
        f"{outside_note(shown.outside, filters.countries, shown.by_country.empty)}"
    ).strip()
    tiles = st.container(horizontal=True)
    tile_help = tile_helps(
        countries_help,
        shown.delayed_names,
        {country_name(code): n for code, n in shown.official.items()},
    )
    tiles.metric(
        str(TILE_LABELS["Incidents"]),
        f"{len(shown.lines):,}",
        help=tile_help["Incidents"],
        border=True,
    )
    tiles.metric(
        str(TILE_LABELS["Countries"]),
        len(shown.by_country),
        help=tile_help["Countries"],
        border=True,
    )
    tiles.metric(
        str(TILE_LABELS["Last 30 days"]),
        int(shown.last_30),
        delta=int(shown.last_30 - shown.previous_30),
        delta_color="inverse",
        help=tile_help["Last 30 days"],
        border=True,
    )
    tiles.metric(
        str(TILE_LABELS["Officially attributed"]),
        shown.official_count,
        help=tile_help["Officially attributed"],
        border=True,
    )
    with st.expander(gettext("What these numbers mean")):
        for code, text in tile_help.items():
            st.markdown(f"**{TILE_LABELS[code]}:** {text}")

    weekly = is_weekly(filters.days)
    st.divider()
    st.subheader(gettext("Events per week") if weekly else gettext("Events per month"))
    marks = tuple(
        (SOURCES[stop.source].short_name, stop_mark(stop.last_day, weekly))
        for stop in stops
        if stop.shown
    )
    st.plotly_chart(
        cache.timeline_chart(shown.timeline, theme, weekly, marks, session_language()),
        config=CHART_CONFIG,
    )
    timeline_text = timeline_notes(stop_texts, left_out_note(shown.left_out, weekly))
    chart_note(timeline_text.visible)
    chart_blocks(timeline_text)
