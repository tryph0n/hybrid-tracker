"""The blocks of the Overview page: the headline figures, the place tiles, the latest events and the timeline."""

from typing import Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import cache
from app.blocks import (
    CHART_CONFIG,
    WHERE_ALL,
    WHERE_KEY,
    Tile,
    chart_blocks,
    chart_card,
    count_tiles,
    incident_table,
    tile_row,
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
    is_weekly,
    last_fetch,
    open_bin_date,
    stop_mark,
)
from tracker.sources import SOURCES

TILE_LABELS = {
    "Incidents": lazy_gettext("Incidents"),
    "Last 30 days": lazy_gettext("Last 30 days"),
    "Countries": lazy_gettext("Countries affected"),
    "Officially attributed": lazy_gettext("Officially attributed"),
}
"""The shown label of each figure, by the code that `tile_helps` uses as its key."""

LATEST_EVENTS = 5
"""The number of events in the table of the latest events."""

LATEST_COLUMNS = ("date", "title", "country_names", "domain_label")
"""The columns of the table of the latest events, in this order: What comes second, so
that the start of each title shows on a narrow screen."""


def last_30_tile(shown: Shown, help_text: str) -> Tile:
    """The tile of the figure "Last 30 days": the count and its change.

    Args:
        shown: The tables of the filter state.
        help_text: The help text of the figure, from `tile_helps`.

    Returns:
        The tile, with the change against the 30 days before and its base period.
    """
    return Tile(
        str(TILE_LABELS["Last 30 days"]),
        int(shown.last_30),
        help=help_text,
        change=int(shown.last_30 - shown.previous_30),
        change_description=gettext("vs. the 30 days before"),
    )


def headline_figures(
    shown: Shown,
    filters: Filters,
    quality: pd.DataFrame | None,
    sources: int,
) -> None:
    """Draw the four headline figures, their notes and the refresh line.

    The four figures are Incidents, Last 30 days, Countries affected and
    Officially attributed, the tiles of one row (`blocks.tile_row`), so they get
    one width and one height, and the row wraps on a narrow screen. Under the row
    come the note on the last 30 days when it shows, the block "What these
    numbers mean" and the refresh line.

    Args:
        shown: The tables of the filter state.
        filters: The filters of the sidebar.
        quality: The quality table of the data, or None when it cannot be read.
        sources: The number of sources that have rows in the data.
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
    tile_row(
        [
            Tile(
                str(TILE_LABELS["Incidents"]),
                f"{incidents:,}",
                help=tile_help["Incidents"],
            ),
            last_30_tile(shown, tile_help["Last 30 days"]),
            Tile(
                str(TILE_LABELS["Countries"]),
                len(shown.by_country),
                help=tile_help["Countries"],
            ),
            Tile(
                str(TILE_LABELS["Officially attributed"]),
                f"{shown.official_count / incidents:.1%}",
                help=tile_help["Officially attributed"],
            ),
        ]
    )
    if shown.last_30_month_dated:
        st.caption(last_30_note())
    with st.expander(gettext("What these numbers mean"), type="compact"):
        for code, text in tile_help.items():
            st.markdown(f"**{TILE_LABELS[code]}:** {text}")
    st.caption(
        refresh_line(last_fetch(quality), sources, has_table=quality is not None)
    )


def timeline_figure(
    shown: Shown,
    stops: list[SourceStop],
    filters: Filters,
    theme: Theme,
    data_date: str,
    language: str,
) -> go.Figure:
    """Return the cached timeline of a filter state, in `language`.

    The page and the warm-up of the server both call this, so the warm-up fills
    the entry that a session reads.

    Args:
        shown: The tables of the filter state.
        stops: The sources that stop before the end of the period.
        filters: The filters of the sidebar.
        theme: The theme of the chart.
        data_date: The date of the data, `Loaded.revision_date`.
        language: The language of the text of the figure.
    """
    weekly = is_weekly(filters.days)
    marks = tuple(
        (SOURCES[stop.source].short_name, stop_mark(stop.last_day, weekly))
        for stop in stops
        if stop.shown
    )
    return cache.timeline_chart(
        shown.timeline, theme, weekly, marks, data_date, language
    )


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
    timeline_text = timeline_notes(
        stop_texts,
        left_out_note(shown.left_out, weekly),
        open_bin_date(shown.timeline["line_date"], data_date, weekly),
    )
    with chart_card(
        gettext("Events per week") if weekly else gettext("Events per month"),
        level=level,
    ):
        st.plotly_chart(
            timeline_figure(
                shown, stops, filters, theme, data_date, session_language()
            ),
            config=CHART_CONFIG,
        )
        st.markdown(timeline_text.visible)
        chart_blocks(timeline_text)


def where_tiles(
    shown: Shown,
    key: cache.StateKey,
    map_page: st.Page,
    events_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the block "Place given by the sources": its heading, the count tiles and a link.

    The tiles are the parts of the split with incidents, with no tile "All
    incidents": the figure Incidents above is the total. The Geography page keeps
    that tile, because it has no such figure. The link under the tiles opens the
    Geography page with the filters of the view.

    Args:
        shown: The tables of the filter state.
        key: The key of the filter state, from `cache.state_key`.
        map_page: The Geography page, which the link under the tiles opens.
        events_page: The Events page, which the tiles open.
        params: The query parameters of the links, as `link_params` gives them.
    """
    st.header(gettext("Place given by the sources"))
    parts = where_parts(cache.where_split_of(shown.lines, key))
    count_tiles(events_page, params, [part for part in parts if part[0] != WHERE_ALL])
    st.page_link(
        map_page,
        label=gettext("See them on the map (Geography)"),
        icon=":material/map:",
        query_params=params,
    )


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
