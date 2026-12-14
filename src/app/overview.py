"""The blocks of the Overview page: the headline figures, the timeline, the small map and the latest events."""

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import (
    CHART_CONFIG,
    chart_blocks,
    chart_note,
    incident_table,
    map_credit,
)
from app.language import session_language
from tracker.display import charts
from tracker.display.charts import Theme
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import country_name
from tracker.display.texts import (
    COUNTRIES_HELP,
    ChartNotes,
    coordinate_sources,
    count_title,
    last_30_note,
    left_out_note,
    no_country_line,
    outside_note,
    refresh_line,
    split_line,
    tile_helps,
    timeline_notes,
)
from tracker.display.views import (
    Filters,
    Shown,
    SourceStop,
    coordinate_coverage,
    has_point,
    is_weekly,
    last_fetch,
    latest_event,
    no_country_places,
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

LATEST_EVENTS = 10
"""The number of events in the table of the latest events."""


def headline_figures(
    shown: Shown, filters: Filters, quality: pd.DataFrame | None, sources: int
) -> None:
    """Draw the four headline figures, their notes and the line of the last refresh.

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
    tiles = st.container(horizontal=True)
    tiles.metric(
        str(TILE_LABELS["Last 30 days"]),
        int(shown.last_30),
        delta=int(shown.last_30 - shown.previous_30),
        delta_color="inverse",
        help=tile_help["Last 30 days"],
        border=True,
    )
    tiles.metric(
        str(TILE_LABELS["Countries"]),
        len(shown.by_country),
        help=tile_help["Countries"],
        border=True,
    )
    tiles.metric(
        str(TILE_LABELS["Officially attributed"]),
        f"{shown.official_count / incidents:.1%}",
        help=tile_help["Officially attributed"],
        border=True,
    )
    tiles.metric(
        str(TILE_LABELS["Latest event"]),
        latest_event(shown.lines),
        help=tile_help["Latest event"],
        border=True,
    )
    if shown.last_30_month_dated:
        st.caption(last_30_note())
    st.caption(
        refresh_line(last_fetch(quality), sources, has_table=quality is not None)
    )
    with st.expander(gettext("What these numbers mean")):
        for code, text in tile_help.items():
            st.markdown(f"**{TILE_LABELS[code]}:** {text}")


def explore(pages: list[st.Page], current: str, params: dict[str, list[str]]) -> None:
    """Draw the Explore line: one link for each page of the navigation but this one.

    The tooltip of each link is the help of its page. The links wrap to the next
    line on a narrow screen.

    Args:
        pages: The pages of the navigation, in order.
        current: The title of the page that draws the line. The default page has
            an empty `url_path`, so the title tells it from the others.
        params: The query parameters of each link, as `link_params` gives them.
    """
    st.markdown(f"**{gettext('Explore')}**")
    links = st.container(horizontal=True)
    for page in pages:
        if page.title != current:
            links.page_link(page, query_params=params)


def timeline(
    shown: Shown,
    stops: list[SourceStop],
    filters: Filters,
    theme: Theme,
    stop_texts: list[str],
) -> None:
    """Draw the timeline by domain with its notes.

    Args:
        shown: The tables of the filter state.
        stops: The sources that stop before the end of the period.
        filters: The filters of the sidebar.
        theme: The theme of the charts.
        stop_texts: The text of each stop.
    """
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


def small_map(
    shown: Shown, theme: Theme, map_page: st.Page, map_params: dict[str, list[str]]
) -> None:
    """Draw the split line, the small map, its credit and its limit.

    The line carries no pointers: the link opens the Map page, which shows the
    incidents that are not on this map.

    Args:
        shown: The tables of the filter state.
        theme: The theme of the charts.
        map_page: The Map page, which the link opens.
        map_params: The query parameters of that link.
    """
    lines = shown.lines
    split = where_split(lines)
    located = lines[has_point(lines)]
    coverage = coordinate_coverage(shown.listed)
    names_with = [cache.SHOWN_NAMES[name] for name in coverage.sources_with]
    names_without = [cache.SHOWN_NAMES[name] for name in coverage.sources_without]
    st.divider()
    st.subheader(gettext("Where"))
    st.markdown(split_line(split, with_bars=False, pointers=False))
    if split.no_country:
        st.markdown(no_country_line(split, no_country_places(lines)))
    st.page_link(
        map_page,
        label=gettext("Open the Map page: points, countries and the other incidents"),
        query_params=map_params,
    )
    st.markdown(f"#### {count_title(split.located, 'located')}")
    if located.empty:
        st.info(
            gettext(
                "None of the selected events has coordinates. Sources with no "
                "coordinates: %(names)s.",
                names=", ".join(names_without),
            )
        )
        return
    st.plotly_chart(
        cache.points_map(
            located,
            shown.in_domain,
            theme,
            session_language(),
            charts.SMALL_MAP_HEIGHT,
        ),
        config=CHART_CONFIG,
    )
    map_credit(theme.dark)
    chart_blocks(
        ChartNotes(
            "",
            (
                (
                    gettext("Sources with and without coordinates"),
                    coordinate_sources(names_with, names_without),
                ),
            ),
        )
    )
    chart_note(
        gettext(
            "This map shows only the incidents that have a point. The line above "
            "counts the others, and the Map page shows them."
        )
    )


def latest_events(shown: Shown) -> None:
    """Draw the table of the latest events, newest first, and its limit."""
    st.divider()
    st.subheader(gettext("Latest events"))
    incident_table(shown.lines.head(LATEST_EVENTS), shown.link_sources)
    st.caption(
        gettext(
            "The %(count)d events with the newest dates, newest first, one line "
            "for each incident. An event with a date known to the month or year "
            "only is dated the 1st of the month or 1 January.",
            count=LATEST_EVENTS,
        )
    )
