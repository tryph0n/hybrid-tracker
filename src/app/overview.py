"""The blocks of the Overview page: the headline figures, the place tiles, the latest incidents, the timeline, the domains, the countries affected and the states named."""

from typing import Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import cache
from app.blocks import (
    ACTORS_ICON,
    MAP_ICON,
    Tile,
    TileLink,
    chart_blocks,
    chart_card,
    count_tiles,
    data_table,
    draw_link,
    filter_link,
    incident_table,
    incidents_bar,
    list_all_link,
    rank_countries_link,
    state_rows,
    states_table,
    tile_row,
    timeline_table_box,
    where_parts,
)
from app.filter_query import (
    ATTRIBUTION_KEY,
    COUNTRIES_KEY,
    PERIOD_KEY,
    SOURCES_KEY,
)
from app.language import session_language
from app.page_controls import WHERE_ALL
from tracker.display.charts import Theme, chart_config
from tracker.display.countries import top_countries
from tracker.display.i18n import gettext
from tracker.display.pages import AUTHORITY_LABEL, PLACE_TILES_HEADING, VS_PRIOR_LABEL
from tracker.display.steps import timeline_inputs
from tracker.display.texts import (
    COUNTRIES_HELP,
    TILE_LABELS,
    figure_values,
    last_30_change,
    last_30_note,
    last_30_sources,
    latest_caption,
    latest_heading,
    left_out_note,
    no_country_note,
    outside_note,
    refresh_of,
    shown_timeline_notes,
    tile_helps,
    timeline_alt,
    timeline_title,
)
from tracker.display.views import (
    Filters,
    Shown,
    SourceStop,
    latest_lines,
)

TOP_ROWS = 5
"""The most rows of the tables of the countries affected and of the states named."""

LATEST_COLUMNS = ("date", "title", "country_names", "domain_label")
"""The columns of the table of the latest incidents, in this order: What comes second, so
that the start of each title shows on a narrow screen."""


def last_30_tile(
    shown: Shown, value: str, help_text: str, link: TileLink | None
) -> Tile:
    """The tile of the figure "Last 30 days": the count, its change and its sources.

    The note names the sources that the figure counts when it leaves one out
    (`last_30_sources`), the words that the front page shows.

    Args:
        shown: The tables of the filter state.
        value: The written count, from `figure_values`.
        help_text: The help text of the figure, from `tile_helps`.
        link: The link under the figure, from `last_30_link`: None when the
            figure is 0.

    Returns:
        The tile, with the change against the 30 days before and its base period.
    """
    return Tile(
        str(TILE_LABELS["Last 30 days"]),
        value,
        help=help_text,
        change=last_30_change(shown),
        change_description=str(VS_PRIOR_LABEL),
        note=last_30_sources(shown.no_delay_sources, shown.delayed_names),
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
    values: dict[str, str],
    incidents_page: st.Page,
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
        values: The written value of each figure, from `figure_values`.
        incidents_page: The Incidents page.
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
            shown,
            values["Last 30 days"],
            helps["Last 30 days"],
            last_30_link(shown, incidents_page, **changes),
        ),
        Tile(
            str(TILE_LABELS["Officially attributed"]),
            values["Officially attributed"],
            help=helps["Officially attributed"],
            link=official_link(shown, incidents_page, **changes),
        ),
    )


def last_30_caption(shown: Shown) -> None:
    """Draw the note on dates known to the month, when "Last 30 days" counts one."""
    if shown.last_30_month_dated:
        st.caption(last_30_note())


def last_30_link(
    shown: Shown, incidents_page: st.Page, **changes: list[str]
) -> TileLink | None:
    """Return the link that lists the incidents of the figure "Last 30 days", None when the figure is 0.

    Args:
        shown: The tables of the filter state.
        incidents_page: The Incidents page.
        **changes: More filters to set, by the key of their widget, for example
            `countries=["FR"]`.
    """
    if not shown.last_30:
        return None
    return filter_link(
        str(TILE_LABELS["Last 30 days"]),
        incidents_page,
        {PERIOD_KEY: "30d", SOURCES_KEY: shown.no_delay_sources, **changes},
    )


def official_link(
    shown: Shown, incidents_page: st.Page, **changes: list[str]
) -> TileLink | None:
    """Return the link that lists the incidents attributed by an authority, None when there are none.

    Args:
        shown: The tables of the filter state.
        incidents_page: The Incidents page.
        **changes: More filters to set, by the key of their widget, for example
            `countries=["FR"]`.
    """
    if not shown.official_count:
        return None
    return filter_link(
        str(AUTHORITY_LABEL),
        incidents_page,
        {ATTRIBUTION_KEY: ["official"], **changes},
    )


def headline_figures(
    shown: Shown,
    filters: Filters,
    quality: pd.DataFrame | None,
    sources: int,
    incidents_page: st.Page,
    countries_page: st.Page,
    params: dict[str, list[str]],
) -> None:
    """Draw the four headline figures, their links, their notes and the refresh line.

    The four figures are Incidents, Last 30 days, Countries affected and
    Officially attributed, the tiles of one row (`blocks.tile_row`), so they get
    one width and one height, and the row wraps on a narrow screen. Each has one
    link at the bottom of its tile, the door to its list: Incidents opens the
    Incidents page and Countries affected the Countries affected page, with the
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
        incidents_page: The Incidents page.
        countries_page: The Countries affected page.
        params: The query parameters of the page links, as `view_params` gives them.
    """
    countries_help = (
        f"{COUNTRIES_HELP} "
        f"{outside_note(shown.outside, filters.countries, shown.by_country.empty)}"
    ).strip()
    tile_help = figure_helps(shown, countries_help)
    values = figure_values(shown)
    last_30, official = shared_tiles(shown, values, incidents_page, tile_help)
    tile_row(
        [
            Tile(
                str(TILE_LABELS["Incidents"]),
                values["Incidents"],
                help=tile_help["Incidents"],
                link=list_all_link(incidents_page, params),
            ),
            last_30,
            Tile(
                str(TILE_LABELS["Countries"]),
                values["Countries"],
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
    inputs = timeline_inputs(filters.days, stops)
    return cache.timeline_chart(
        shown.timeline,
        theme,
        inputs.weekly,
        inputs.marks,
        data_date,
        shown.first_day,
        language,
    )


def timeline(
    shown: Shown,
    stops: list[SourceStop],
    filters: Filters,
    theme: Theme,
    data_date: str,
    level: Literal[2, 3],
    group: str | None = None,
) -> None:
    """Draw the timeline by domain with its notes and its table.

    When every incident leaves the bars, the note that says so stands in for the
    chart, its other notes and its table: they are all about bars.

    Args:
        shown: The tables of the filter state.
        stops: The sources that stop before the end of the period.
        filters: The filters of the sidebar.
        theme: The theme of the charts.
        data_date: The date of the data, `Loaded.revision_date`: the bar of its
            bin is drawn lighter. An empty text draws every bar in full.
        level: The level of the heading: 2 for a section, 3 for a sub-section.
        group: The country that the chart is about, for its name, or None when it
            shows the whole selection.
    """
    weekly = timeline_inputs(filters.days, stops).weekly
    if shown.timeline.empty:
        with chart_card(timeline_title(weekly), level=level):
            st.markdown(left_out_note(shown.left_out, weekly))
        return
    timeline_text = shown_timeline_notes(shown, stops, weekly, data_date)
    with chart_card(timeline_title(weekly), level=level):
        st.plotly_chart(
            timeline_figure(
                shown, stops, filters, theme, data_date, session_language()
            ),
            config=chart_config(),
            alt=timeline_alt(weekly, group),
        )
        st.markdown(timeline_text.visible)
        chart_blocks(timeline_text)
    timeline_table_box(shown.timeline, weekly, theme, group)


def where_tiles(
    shown: Shown,
    key: cache.StateKey,
    map_page: st.Page,
    incidents_page: st.Page,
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
        incidents_page: The Incidents page, which the tiles open.
        params: The query parameters of the links, as `view_params` gives them.
    """
    st.header(str(PLACE_TILES_HEADING))
    parts = where_parts(cache.where_split_of(shown.lines, key))
    count_tiles(
        incidents_page, params, [part for part in parts if part.code != WHERE_ALL]
    )
    st.page_link(
        map_page,
        label=gettext("See them on the map (Geography)"),
        icon=MAP_ICON,
        query_params=params,
    )


def latest_incidents(
    shown: Shown, incidents_page: st.Page, incidents_params: dict[str, list[str]]
) -> None:
    """Draw the table of the latest incidents, newest first, its caption and a link.

    The link "All incidents" opens the Incidents page, which lists every
    incident, as the link of the figure Incidents does.

    Args:
        shown: The tables of the filter state.
        incidents_page: The Incidents page.
        incidents_params: The query parameters of the link, as `view_params` gives them.
    """
    latest = latest_lines(shown)
    st.header(latest_heading())
    incident_table(
        latest,
        shown.link_sources,
        gettext("Latest incidents"),
        columns=LATEST_COLUMNS,
    )
    st.caption(latest_caption(len(latest)))
    draw_link(list_all_link(incidents_page, incidents_params))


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
        data_table(
            top[["country", "events"]],
            alt=gettext("Countries affected, with the incidents of each"),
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
        label=gettext("See all states named"),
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
