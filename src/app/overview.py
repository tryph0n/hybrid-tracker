"""The blocks of the Overview page: the headline figures, the timeline and the latest events."""

from typing import Literal

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import (
    CHART_CONFIG,
    WHERE_ALL,
    WHERE_KEY,
    chart_blocks,
    chart_card,
    count_tiles,
    incident_table,
    where_parts,
)
from app.language import session_language
from tracker.display.charts import Theme
from tracker.display.i18n import gettext, lazy_gettext, ngettext
from tracker.display.labels import country_name
from tracker.display.texts import (
    COUNTRIES_HELP,
    last_30_note,
    left_out_note,
    outside_note,
    refresh_line,
    tile_helps,
    timeline_notes,
)
from tracker.display.views import (
    Filters,
    Shown,
    SourceStop,
    bin_start,
    is_weekly,
    last_fetch,
    latest_event,
    stop_mark,
    where_split,
)
from tracker.sources import SOURCES

TILE_LABELS = {
    "Last 30 days": lazy_gettext("Last 30 days"),
    "Countries": lazy_gettext("Countries affected"),
    "Officially attributed": lazy_gettext("Officially attributed"),
    "Latest event": lazy_gettext("Latest event"),
}
"""The shown label of each figure, by the code that `tile_helps` uses as its key."""

LATEST_EVENTS = 5
"""The number of events in the table of the latest events."""

LATEST_COLUMNS = ("date", "country_names", "domain_label", "title")
"""The columns of the table of the latest events: the head of the Events table."""


def headline_figures(
    shown: Shown,
    filters: Filters,
    quality: pd.DataFrame | None,
    sources: int,
    data_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the four headline figures, their notes, the refresh line and its link.

    The four figures are four columns of one row, so they get one width and one
    height, and they stack on a narrow screen.

    Args:
        shown: The tables of the filter state.
        filters: The filters of the sidebar.
        quality: The quality table of the data, or None when it cannot be read.
        sources: The number of sources that have rows in the data.
        data_page: The Data and method page, which the refresh line sums up.
        params: The query parameters of the link, as `link_params` gives them.
    """
    countries_help = (
        f"{COUNTRIES_HELP} "
        f"{outside_note(shown.outside, filters.countries, shown.by_country.empty)}"
    ).strip()
    incidents = len(shown.lines)
    tile_help = tile_helps(
        countries_help,
        shown.delayed_names,
        {country_name(code): n for code, n in shown.official.items()},
        shown.official_count,
        incidents,
    )
    last_30, countries, attributed, latest = st.columns(4)
    last_30.metric(
        str(TILE_LABELS["Last 30 days"]),
        int(shown.last_30),
        delta=int(shown.last_30 - shown.previous_30),
        delta_color="inverse",
        help=tile_help["Last 30 days"],
        border=True,
        height="stretch",
    )
    countries.metric(
        str(TILE_LABELS["Countries"]),
        len(shown.by_country),
        help=tile_help["Countries"],
        border=True,
        height="stretch",
    )
    attributed.metric(
        str(TILE_LABELS["Officially attributed"]),
        f"{shown.official_count / incidents:.1%}",
        help=tile_help["Officially attributed"],
        border=True,
        height="stretch",
    )
    latest.metric(
        str(TILE_LABELS["Latest event"]),
        latest_event(shown.lines),
        help=tile_help["Latest event"],
        border=True,
        height="stretch",
    )
    if shown.last_30_month_dated:
        st.caption(last_30_note())
    st.caption(
        refresh_line(last_fetch(quality), sources, has_table=quality is not None)
    )
    st.page_link(
        data_page,
        icon=":material/dataset:",
        query_params=params,
    )
    with st.expander(gettext("What these numbers mean"), type="compact"):
        for code, text in tile_help.items():
            st.markdown(f"**{TILE_LABELS[code]}:** {text}")


def timeline(
    shown: Shown,
    stops: list[SourceStop],
    filters: Filters,
    theme: Theme,
    stop_texts: list[str],
    data_date: str,
    level: Literal[2, 3],
) -> None:
    """Draw the timeline by domain with its notes.

    Args:
        shown: The tables of the filter state.
        stops: The sources that stop before the end of the period.
        filters: The filters of the sidebar.
        theme: The theme of the charts.
        stop_texts: The text of each stop.
        data_date: The date of the data, `Loaded.revision_date`: the bar of its
            bin is drawn lighter. An empty text draws every bar in full.
        level: The level of the heading: 2 for a section, 3 for a sub-section.
    """
    weekly = is_weekly(filters.days)
    marks = tuple(
        (SOURCES[stop.source].short_name, stop_mark(stop.last_day, weekly))
        for stop in stops
        if stop.shown
    )
    open_bin = bin_start(data_date, weekly)
    drawn = shown.timeline["line_date"].dt.to_period("W" if weekly else "M")
    has_open_bar = open_bin is not None and bool(
        (drawn.dt.start_time == open_bin).any()
    )
    timeline_text = timeline_notes(
        stop_texts,
        left_out_note(shown.left_out, weekly),
        data_date if has_open_bar else "",
    )
    with chart_card(
        gettext("Events per week") if weekly else gettext("Events per month"),
        level=level,
    ):
        st.plotly_chart(
            cache.timeline_chart(
                shown.timeline, theme, weekly, marks, data_date, session_language()
            ),
            config=CHART_CONFIG,
        )
        st.markdown(timeline_text.visible)
        chart_blocks(timeline_text)


def where_tiles(
    shown: Shown,
    map_page: st.Page,
    events_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the link to the Geography page and the count tiles of the split.

    The Geography page opens with the same link and tiles, so both pages show the
    split first.

    Args:
        shown: The tables of the filter state.
        map_page: The Geography page, which the link opens.
        events_page: The Events page, which the tiles open.
        params: The query parameters of the links, as `link_params` gives them.
    """
    st.page_link(
        map_page,
        label=gettext("Open the Geography page: points and countries"),
        icon=":material/map:",
        query_params=params,
    )
    count_tiles(events_page, params, where_parts(where_split(shown.lines)))


def latest_events(
    shown: Shown, events_page: st.Page, events_params: dict[str, list[str]]
) -> None:
    """Draw the table of the latest events, newest first, its caption and a link.

    The link opens the Events page, which lists every incident.

    Args:
        shown: The tables of the filter state.
        events_page: The Events page.
        events_params: The query parameters of the link, as `link_params` gives them.
    """
    latest = shown.lines.head(LATEST_EVENTS)
    st.header(gettext("Latest events"))
    incident_table(latest, shown.link_sources, columns=LATEST_COLUMNS)
    st.caption(
        ngettext(
            "The event with the newest date. An event with a date known to the "
            "month or year only is dated the 1st of the month or 1 January.",
            "The %(count)d events with the newest dates, newest first, one line "
            "for each incident. An event with a date known to the month or year "
            "only is dated the 1st of the month or 1 January.",
            len(latest),
        )
    )
    st.page_link(
        events_page,
        icon=":material/list:",
        query_params={**events_params, WHERE_KEY: [WHERE_ALL]},
    )
