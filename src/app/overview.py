"""The blocks of the Overview page: the headline figures, the place tiles, the latest events, the timeline, the domains, the countries affected and the states named."""

from typing import Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import cache
from app.blocks import (
    ACTORS_ICON,
    AUTHORITY_LABEL,
    MAP_ICON,
    WHERE_ALL,
    Tile,
    TileLink,
    chart_blocks,
    chart_card,
    chart_config,
    count_tiles,
    draw_link,
    filter_link,
    incident_table,
    incidents_bar,
    list_all_link,
    rank_countries_link,
    state_rows,
    states_table,
    stop_texts,
    tile_row,
    where_parts,
)
from app.filter_query import (
    ATTRIBUTION_KEY,
    COUNTRIES_KEY,
    PERIOD_KEY,
    SOURCES_KEY,
)
from app.language import session_language
from tracker.display import formats
from tracker.display.charts import Theme
from tracker.display.countries import top_countries
from tracker.display.i18n import gettext, lazy_gettext, ngettext
from tracker.display.labels import SOURCE_NAMES
from tracker.display.texts import (
    COUNTRIES_HELP,
    last_30_note,
    left_out_note,
    no_country_note,
    outside_note,
    refresh_of,
    tile_helps,
    timeline_notes,
    timeline_title,
)
from tracker.display.views import (
    Filters,
    Shown,
    SourceStop,
    is_weekly,
    open_bin_date,
    stop_mark,
)

TILE_LABELS = {
    "Incidents": lazy_gettext("Incidents"),
    "Last 30 days": lazy_gettext("Last 30 days"),
    "Countries": lazy_gettext("Countries affected"),
    "Officially attributed": lazy_gettext("Officially attributed"),
}
"""The shown label of each figure, by the code that `tile_helps` uses as its key."""

TOP_ROWS = 5
"""The most rows of the tables of the countries affected and of the states named."""

LATEST_EVENTS = 5
"""The number of events in the table of the latest events."""

LATEST_COLUMNS = ("date", "title", "country_names", "domain_label")
"""The columns of the table of the latest events, in this order: What comes second, so
that the start of each title shows on a narrow screen."""


def last_30_tile(shown: Shown, help_text: str, link: TileLink | None) -> Tile:
    """The tile of the figure "Last 30 days": the count and its change.

    Args:
        shown: The tables of the filter state.
        help_text: The help text of the figure, from `tile_helps`.
        link: The link under the figure, from `last_30_link`: None when the
            figure is 0.

    Returns:
        The tile, with the change against the 30 days before and its base period.
    """
    return Tile(
        str(TILE_LABELS["Last 30 days"]),
        formats.number(int(shown.last_30)),
        help=help_text,
        change=formats.number(int(shown.last_30 - shown.previous_30)),
        change_description=gettext("vs. prior 30 days"),
        link=link,
    )


def figure_helps(shown: Shown, countries_help: str = "") -> dict[str, str]:
    """Return the help text of each headline figure of the tables.

    Args:
        shown: The tables of the filter state.
        countries_help: The help text of the Countries tile, when the page has one.
    """
    return tile_helps(
        countries_help,
        shown.delayed_names,
        shown.official,
        shown.official_count,
        len(shown.lines),
    )


def shared_tiles(
    shown: Shown,
    events_page: st.Page,
    helps: dict[str, str],
    country: str | None = None,
) -> tuple[Tile, Tile]:
    """Return the tiles "Last 30 days" and "Officially attributed".

    The Overview and the Countries affected page both draw these two figures from
    here, so a change of their rule reaches both pages. The note on the dates
    known to the month shows under the row that these tiles join, so it is drawn
    by `last_30_caption`.

    Args:
        shown: The tables of the filter state.
        events_page: The Events page.
        helps: The help texts, from `figure_helps`.
        country: The two-letter code of the country of the page, for the Countries
            filter of the links, or None when the page has no country. No other
            filter can change a link, so each link opens as many incidents as
            its figure counts.

    Returns:
        The two tiles, in the order of the headline figures.
    """
    changes = {COUNTRIES_KEY: [country]} if country else {}
    return (
        last_30_tile(
            shown, helps["Last 30 days"], last_30_link(shown, events_page, **changes)
        ),
        Tile(
            str(TILE_LABELS["Officially attributed"]),
            formats.share(shown.official_count / len(shown.lines)),
            help=helps["Officially attributed"],
            link=official_link(shown, events_page, **changes),
        ),
    )


def last_30_caption(shown: Shown) -> None:
    """Draw the note on dates known to the month, when "Last 30 days" counts one."""
    if shown.last_30_month_dated:
        st.caption(last_30_note())


def last_30_link(
    shown: Shown, events_page: st.Page, **changes: list[str]
) -> TileLink | None:
    """Return the link that lists the incidents of the figure "Last 30 days", None when the figure is 0.

    Args:
        shown: The tables of the filter state.
        events_page: The Events page.
        **changes: More filters to set, by the key of their widget, for example
            `countries=["FR"]`.
    """
    if not shown.last_30:
        return None
    return filter_link(
        str(TILE_LABELS["Last 30 days"]),
        events_page,
        {PERIOD_KEY: "30d", SOURCES_KEY: shown.no_delay_sources, **changes},
    )


def official_link(
    shown: Shown, events_page: st.Page, **changes: list[str]
) -> TileLink | None:
    """Return the link that lists the incidents attributed by an authority, None when there are none.

    Args:
        shown: The tables of the filter state.
        events_page: The Events page.
        **changes: More filters to set, by the key of their widget, for example
            `countries=["FR"]`.
    """
    if not shown.official_count:
        return None
    return filter_link(
        str(AUTHORITY_LABEL),
        events_page,
        {ATTRIBUTION_KEY: ["official"], **changes},
    )


def headline_figures(
    shown: Shown,
    filters: Filters,
    quality: pd.DataFrame | None,
    sources: int,
    events_page: st.Page,
    countries_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the four headline figures, their links, their notes and the refresh line.

    The four figures are Incidents, Last 30 days, Countries affected and
    Officially attributed, the tiles of one row (`blocks.tile_row`), so they get
    one width and one height, and the row wraps on a narrow screen. Each has one
    link at the bottom of its tile, the door to its list: Incidents opens the
    Events page and Countries affected the Countries affected page, with the
    filters of the view; Last 30 days and Officially attributed are page links
    that set the filters of their list on a click (`blocks.filter_link`). A link
    to a list of incidents has as many incidents behind it as its figure counts,
    and a figure of 0 has no link. Under the row come the note on the last 30
    days when it shows and the refresh line. The help of a figure is only in its
    help icon.

    Args:
        shown: The tables of the filter state.
        filters: The filters of the sidebar.
        quality: The quality table of the data, or None when it cannot be read.
        sources: The number of sources that have rows in the data.
        events_page: The Events page.
        countries_page: The Countries affected page.
        params: The query parameters of the page links, as `view_params` gives them.
    """
    countries_help = (
        f"{COUNTRIES_HELP} "
        f"{outside_note(shown.outside, filters.countries, shown.by_country.empty)}"
    ).strip()
    incidents = len(shown.lines)
    tile_help = figure_helps(shown, countries_help)
    last_30, official = shared_tiles(shown, events_page, tile_help)
    tile_row(
        [
            Tile(
                str(TILE_LABELS["Incidents"]),
                formats.number(incidents),
                help=tile_help["Incidents"],
                link=list_all_link(events_page, params),
            ),
            last_30,
            Tile(
                str(TILE_LABELS["Countries"]),
                formats.number(len(shown.by_country)),
                help=tile_help["Countries"],
                link=rank_countries_link(countries_page, params),
            ),
            official,
        ]
    )
    last_30_caption(shown)
    st.caption(refresh_of(quality, sources))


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
        (SOURCE_NAMES[stop.source], stop_mark(stop.last_day, weekly))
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
    data_date: str,
    level: Literal[2, 3],
) -> None:
    """Draw the timeline by domain with its notes.

    Args:
        shown: The tables of the filter state.
        stops: The sources that stop before the end of the period.
        filters: The filters of the sidebar.
        theme: The theme of the charts.
        data_date: The date of the data, `Loaded.revision_date`: the bar of its
            bin is drawn lighter. An empty text draws every bar in full.
        level: The level of the heading: 2 for a section, 3 for a sub-section.
    """
    weekly = is_weekly(filters.days)
    timeline_text = timeline_notes(
        stop_texts(stops),
        left_out_note(shown.left_out, weekly),
        open_bin_date(shown.timeline["line_date"], data_date, weekly),
    )
    with chart_card(timeline_title(weekly), level=level):
        st.plotly_chart(
            timeline_figure(
                shown, stops, filters, theme, data_date, session_language()
            ),
            config=chart_config(),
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
        params: The query parameters of the links, as `view_params` gives them.
    """
    st.header(gettext("Place given by the sources"))
    parts = where_parts(cache.where_split_of(shown.lines, key))
    count_tiles(events_page, params, [part for part in parts if part.code != WHERE_ALL])
    st.page_link(
        map_page,
        label=gettext("See them on the map (Geography)"),
        icon=MAP_ICON,
        query_params=params,
    )


def latest_events(
    shown: Shown, events_page: st.Page, events_params: dict[str, list[str]]
) -> None:
    """Draw the table of the latest events, newest first, its caption and a link.

    The link "All incidents" opens the Events page, which lists every
    incident, as the link of the figure Incidents does.

    Args:
        shown: The tables of the filter state.
        events_page: The Events page.
        events_params: The query parameters of the link, as `view_params` gives them.
    """
    latest = shown.lines.head(LATEST_EVENTS)
    st.header(gettext("Latest events"))
    incident_table(latest, shown.link_sources, columns=LATEST_COLUMNS)
    st.caption(
        ngettext(
            "The event with the newest date. An event with a date known to the "
            "month or year only shows the month or the year, and stands at the 1st "
            "of the month or 1 January in the order.",
            "The %(count)d events with the newest dates, newest first, one line "
            "for each incident. An event with a date known to the month or year "
            "only shows the month or the year, and stands at the 1st of the "
            "month or 1 January in the order.",
            len(latest),
        )
    )
    draw_link(list_all_link(events_page, events_params))


def countries_block(
    shown: Shown,
    filters: Filters,
    theme: Theme,
    countries_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the countries affected: the first states of the ranking and a link.

    The rows and their order are those of the Countries affected page
    (`countries.top_countries`), with the counts of the filters of the view,
    the Countries filter included, so the block agrees with the figure above.
    With no state of the list in the selection, a line stands in for the table.

    Args:
        shown: The tables of the filter state.
        filters: The filters of the sidebar.
        theme: The theme of the session.
        countries_page: The Countries affected page, which the link opens.
        params: The query parameters of the link, as `view_params` gives them.
    """
    top = top_countries(shown.by_country, TOP_ROWS)
    if top.empty:
        st.header(gettext("Countries affected"))
        st.markdown(no_country_note(shown.outside, filters.countries))
    else:
        st.header(gettext("Countries affected: top %(count)d", count=len(top)))
        st.dataframe(
            top[["country", "events"]],
            hide_index=True,
            placeholder="",
            column_config={
                "country": gettext("Country"),
                "events": incidents_bar(len(shown.lines), theme),
            },
        )
    draw_link(rank_countries_link(countries_page, params))


def states_block(
    shown: Shown,
    key: cache.StateKey,
    theme: Theme,
    actors_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the states named by the sources: the first entries of the Actors list and a link.

    The entries are the first of the Actors page (`blocks.state_rows`): the states with the count of each level, and the row
    "No state named" at the place of its expander, with no level count. It is
    not here when its place is after the fifth entry. With no state named, it is
    the one row.

    Args:
        shown: The tables of the filter state.
        key: The key of the filter state, from `cache.state_key`.
        theme: The theme of the session.
        actors_page: The Actors page, which the link opens.
        params: The query parameters of the link, as `view_params` gives them.
    """
    top = state_rows(shown, key, TOP_ROWS)
    st.header(gettext("States named by the sources: top %(count)d", count=len(top)))
    states_table(top, len(shown.lines), theme)
    st.page_link(
        actors_page,
        label=gettext("See all states named (Actors)"),
        icon=ACTORS_ICON,
        query_params=params,
    )


def named_blocks(
    shown: Shown,
    key: cache.StateKey,
    filters: Filters,
    theme: Theme,
    countries_page: st.Page,
    actors_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the countries affected and the states named side by side, then one caption.

    The columns are in the order of the top menu, and they stack on a narrow
    screen. Neither block is in a card, because each holds a table.

    Args:
        shown: The tables of the filter state.
        key: The key of the filter state, from `cache.state_key`.
        filters: The filters of the sidebar.
        theme: The theme of the session.
        countries_page: The Countries affected page.
        actors_page: The Actors page.
        params: The query parameters of the links, as `view_params` gives them.
    """
    left, right = st.columns(2)
    with left:
        countries_block(shown, filters, theme, countries_page, params)
    with right:
        states_block(shown, key, theme, actors_page, params)
    st.caption(
        gettext(
            "Each bar is the share of the incidents of the selection. An incident "
            "can count in several countries, several states and several levels. "
            "A state count is what a source states, at the level that the source "
            "gives, not an established fact."
        )
    )
