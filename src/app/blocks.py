"""The blocks that the chart sections share."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Literal, NamedTuple
from urllib.parse import parse_qs

import pandas as pd
import streamlit as st

from app import cache, language
from app.language import session_language
from app.state import set_filters, view_state
from tracker.display.charts import Theme
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.texts import ChartNotes, data_line, filter_line, stop_text
from tracker.display.views import Shown, SourceStop, Tables, WhereSplit
from tracker.sources import SOURCES

CHART_CONFIG = {"scrollZoom": False}
"""The Plotly config of each chart of the page."""

WHERE_KEY = "where"
"""The address parameter and the widget key of the filter by place of the Events page."""

WHERE_ALL = "all"
"""The code of the place filter that keeps every incident."""

ATTRIBUTION_KEY = "attributions"
"""The key of the Attribution filter of the sidebar, also its name in the address."""

LIST_ICON = ":material/list:"
"""The icon of a link or button that opens a list of incidents."""

RANK_ICON = ":material/leaderboard:"
"""The icon of a link that opens the Countries affected page."""

LIST_ALL_LABEL = lazy_gettext("List all the incidents")
"""The label of every link that opens the list of all the incidents."""

EVENTS_PATH = "events"
"""The address path of the Events page."""

EVENTS_REQUEST_KEY = "events_requested_from"
"""The session key that holds the page of a click that asks for the Events page."""

OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"
"""The copyright page of OpenStreetMap, the same link in every language."""

OPENFREEMAP_URL = "https://openfreemap.org"
"""The site of the provider of the dark basemap."""

OPENMAPTILES_URL = "https://openmaptiles.org/"
"""The site of the schema and design of the dark basemap, as its licence asks."""


def link_params(
    query: str, language_code: str, in_address: bool
) -> dict[str, list[str]]:
    """Return the query parameters of a link from one page to another.

    A link opened in a new tab starts a session that takes the filters from the
    address only, so the link carries them. `lang` goes along only when the
    address of the view holds it, so that the filters and the language stay the
    same from page to page.

    Args:
        query: The query string of the filters, as `share_query` gives it.
        language_code: The language of the view.
        in_address: True when the address of the view holds `lang`.
    """
    params = parse_qs(query, keep_blank_values=True)
    if in_address:
        params[language.PARAM] = [language_code]
    return params


def request_events_page(filters: Mapping[str, str | list[str]]) -> None:
    """Write the filters into the session and note the page of the click: runs on the click.

    A click must write the filters before the next run draws the sidebar,
    because Streamlit refuses a write to the key of a widget that the run has
    already drawn. The page is the one of the last run, which drew the button.

    Args:
        filters: The value of each filter to set, by the key of its widget: a
            list for a multiselect, a string for the Period.
    """
    set_filters(filters)
    st.session_state[EVENTS_REQUEST_KEY] = view_state().page


def events_button(
    label: str,
    filters: Mapping[str, str | list[str]],
    *,
    key: str | None = None,
    stretch: bool = False,
) -> None:
    """Draw a button that opens the Events page with these filters set.

    The click calls `request_events_page`, and the entry point calls
    `open_requested_events_page` on the next run.

    Args:
        label: The text of the button.
        filters: The filters to set, by the key of their widget in the sidebar,
            for example `{"countries": ["FR"]}` or `{"period": "30d"}`.
        key: The key of the button, when two buttons of a page share a label.
        stretch: True to give the button the width of its container.
    """
    st.button(
        label,
        on_click=request_events_page,
        args=(filters,),
        icon=LIST_ICON,
        key=key,
        width="stretch" if stretch else "content",
    )


def open_requested_events_page(page_of: Callable[[str], st.Page]) -> None:
    """Open the Events page when the click of a button on this page asked for it.

    The address of an open session does not set a filter, so the click writes
    the filters into the session, then this run opens the page with the address
    of the view, which holds them, and `where=all` (a link from another page
    carries `where`, so the Events page opens the whole list and not the place
    chosen on an earlier visit). The entry point calls it after the sidebar is
    drawn, before the page runs, so the switch does not wait for the button to
    be drawn again: the click can change what the page shows, and the browser
    then drops the button. A request is read once. It counts only when the page
    that runs is the page of the click: the browser can merge a click with a
    move to another page, and the request must not outlive that run.

    Args:
        page_of: Gives the page of an address path.
    """
    requested_from = st.session_state.pop(EVENTS_REQUEST_KEY, None)
    view = view_state()
    if requested_from is None or requested_from != view.page:
        return
    params = link_params(view.query, view.language, language.PARAM in st.query_params)
    params[WHERE_KEY] = [WHERE_ALL]
    st.switch_page(page_of(EVENTS_PATH), query_params=params)


class WherePart(NamedTuple):
    """One part of the split: its tile and the link under it."""

    code: str
    """The code of the place filter of the Events page."""

    label: str
    """The label of the tile, in the words of the split line."""

    incidents: int
    """The incidents of the part."""

    link: str
    """The label of the link that lists the part: one label for each list."""


def where_parts(split: WhereSplit) -> list[WherePart]:
    """Return the code, the label, the count and the link label of each part of the split.

    The order is the one of the split line and of the place filter of the Events
    page: all, at a place, in a country only, with no country. A part with no
    incident is left out, because a link to an empty list shows only a message.
    The "all" part stays: a page stops before its sections when no incident is
    left. A label uses the words of the split line, so "at sea only" when every
    incident with no country is at sea; the link label follows it.

    Args:
        split: The counts from `where_split`.
    """
    parts = [
        WherePart(
            WHERE_ALL, gettext("All incidents"), split.total, str(LIST_ALL_LABEL)
        ),
        WherePart(
            "located",
            gettext("At a place"),
            split.located,
            gettext("List the incidents at a place"),
        ),
        WherePart(
            "country",
            gettext("In a country only"),
            split.countries_only,
            gettext("List the incidents in a country only"),
        ),
        WherePart(
            "none",
            gettext("At sea only") if split.at_sea else gettext("With no country"),
            split.no_country,
            gettext("List the incidents at sea only")
            if split.at_sea
            else gettext("List the incidents with no country"),
        ),
    ]
    return [part for part in parts if part.code == WHERE_ALL or part.incidents]


@dataclass(frozen=True)
class TileLink:
    """The link of a tile that only opens a page: a `st.page_link`."""

    page: st.Page
    """The page that the link opens."""

    label: str
    """The text of the link."""

    icon: str
    """The icon of the link."""

    params: dict[str, list[str]]
    """The query parameters of the link."""


@dataclass(frozen=True)
class FilterLink:
    """The link of a tile that sets filters and opens the Events page: an `events_button`."""

    label: str
    """The text of the button."""

    filters: dict[str, str | list[str]]
    """The filters to set, by the key of their widget in the sidebar."""


def events_link(
    label: str, events_page: st.Page, params: dict[str, list[str]], code: str
) -> TileLink:
    """Return the link that opens the Events page on one part of the incidents.

    Args:
        label: The label of the list, one for each list.
        events_page: The Events page.
        params: The query parameters of the links, as `link_params` gives them.
        code: The code of the place filter: `where` in the address.
    """
    return TileLink(events_page, label, LIST_ICON, {**params, WHERE_KEY: [code]})


def list_all_link(events_page: st.Page, params: dict[str, list[str]]) -> TileLink:
    """Return the link "List all the incidents", the same on every page that has it."""
    return events_link(str(LIST_ALL_LABEL), events_page, params, WHERE_ALL)


def rank_countries_link(
    countries_page: st.Page, params: dict[str, list[str]]
) -> TileLink:
    """Return the link "Rank the countries" to the Countries affected page."""
    return TileLink(countries_page, gettext("Rank the countries"), RANK_ICON, params)


def draw_link(link: TileLink | FilterLink, *, stretch: bool = False) -> None:
    """Draw a tile or block link: a page link, or an Events button that sets filters.

    Args:
        link: A page link, or a button that sets filters first.
        stretch: True to give the link the width of its container.
    """
    if isinstance(link, FilterLink):
        events_button(link.label, link.filters, stretch=stretch)
    else:
        st.page_link(
            link.page,
            label=link.label,
            icon=link.icon,
            width="stretch" if stretch else "content",
            query_params=link.params,
        )


@dataclass(frozen=True)
class Tile:
    """The data of one tile: a figure and, when it has one, its link."""

    label: str
    """The label of the figure."""

    value: str | int
    """The figure, as the tile shows it."""

    help: str | None = None
    """The help text of the figure, shown on its help icon."""

    change: int | None = None
    """The change of the figure, shown under it.

    `tile_row` draws every change grey, whatever its sign, because a colour
    would judge a change that the page only states.
    """

    change_description: str | None = None
    """The base period of the change, shown next to its number."""

    link: TileLink | FilterLink | None = None
    """The link under the figure: a page link, or a button that sets filters."""


TILE_COLUMNS = 4
"""The most columns of a row of tiles: the longest rows of the site have four."""

TILE_MIN_WIDTH = 160
"""The narrowest column of a row of tiles, in pixels: no label and no value of a
headline figure is cut at that width."""


def tile_row(tiles: Sequence[Tile]) -> None:
    """Draw a row of tiles: the one form of every figure and count tile.

    The row is a grid of at most four columns, none narrower than 160 px, so it
    wraps one column at a time on a narrow screen. A row of fewer than four tiles
    keeps the column width of a row of four. Each tile is one bordered cell that
    holds the figure and its link, so the tiles of a row have one height and the
    link sits in the frame of its figure. The figure has no border of its own,
    because a frame in a cell draws two borders. The tiles set no colour, so the
    theme colours apply, and every change is grey, whatever its sign.

    Args:
        tiles: The tiles of the row, in order.
    """
    grid = st.grid(TILE_COLUMNS, min_column_width=TILE_MIN_WIDTH, border=True)
    for tile in tiles:
        with grid.cell():
            st.metric(
                tile.label,
                tile.value,
                delta=tile.change,
                delta_color="off",
                delta_description=tile.change_description,
                help=tile.help,
            )
            if tile.link:
                draw_link(tile.link, stretch=True)


def count_tiles(
    events_page: st.Page,
    params: dict[str, list[str]],
    tiles: list[WherePart],
) -> None:
    """Draw a row of count tiles, each with the link that opens its list.

    A tile is a cell of the tile row (`tile_row`) with the count, a label and the
    link that names its list (`WherePart.link`). The row wraps onto more rows on
    a narrow screen. The count is written as the split line writes it.

    Args:
        events_page: The Events page.
        params: The query parameters of the links, as `link_params` gives them.
        tiles: The parts of the split to draw, from `where_parts`.
    """
    tile_row(
        [
            Tile(
                part.label,
                f"{part.incidents:,}",
                link=events_link(part.link, events_page, params, part.code),
            )
            for part in tiles
        ]
    )


def map_credit(dark: bool) -> None:
    """Show the credit of the tiles of the map right under it.

    The credit control of the map folds after a pan, so this caption stays in view.
    The dark basemap is an OpenMapTiles style served by OpenFreeMap, so its caption
    names both with the OpenStreetMap credit.

    Args:
        dark: True when the map draws the dark basemap.
    """
    osm = f"[{gettext('© OpenStreetMap contributors')}]({OSM_COPYRIGHT_URL})"
    if dark:
        st.caption(
            f"[OpenFreeMap]({OPENFREEMAP_URL}) "
            f"[© OpenMapTiles]({OPENMAPTILES_URL}) {osm}"
        )
    else:
        st.caption(osm)


@contextmanager
def chart_card(heading: str, level: Literal[2, 3]) -> Iterator[None]:
    """Open the card of a chart: one bordered block that holds the heading first.

    Draw inside it, in this order: the toggle, the chart, its credit, its note,
    its captions, its link and its help blocks. The note is body text
    (`st.markdown`) with no frame, because a frame in a frame draws two borders.
    A table is never drawn inside a card, because a table draws its own frame.

    Args:
        heading: The heading of the chart.
        level: 2 when the chart is a section of the page (`st.header`), 3 when it
            is a sub-section of a section (`st.subheader`).
    """
    with st.container(border=True):
        if level == 2:
            st.header(heading)
        else:
            st.subheader(heading)
        yield


def chart_note(text: str) -> None:
    """Show a note that has no chart as body text in a bordered block.

    The note of a chart goes in the card of its chart, as body text with no frame.
    """
    with st.container(border=True):
        st.markdown(text)


def chart_blocks(notes: ChartNotes) -> None:
    """Show the help blocks of a chart, one compact expander each, closed on load.

    A compact expander has no frame, so the blocks sit in the card of the chart.
    """
    for label, paragraphs in notes.blocks:
        with st.expander(label, type="compact"):
            for paragraph in paragraphs:
                st.markdown(paragraph)


def stop_texts(stops: list[SourceStop]) -> list[str]:
    """Return the text of each source that stops its data before the period."""
    return [
        stop_text(stop, cache.SHOWN_NAMES[stop.source], SOURCES[stop.source].gap_reason)
        for stop in stops
    ]


def shown_or_stop(tables: Tables) -> Shown:
    """Return the tables to draw, or tell that no event matches the filters and stop.

    The message and the notes of the stops come from here for every page that
    needs events, so the pages do not drift.

    Args:
        tables: The tables of the filter state, from `cache.tables_of` or `cache.tables_at`.
    """
    if tables.shown is not None:
        return tables.shown
    st.info(gettext("No event matches these filters."))
    if tables.stops:
        chart_note("\n\n".join(stop_texts(tables.stops)))
    st.stop()


def count_of(tables: Tables) -> int:
    """Return the number of incidents that the tables count, 0 when none is left."""
    return 0 if tables.shown is None else len(tables.shown.lines)


def show_filter_line(slot: Any, loaded: cache.Loaded, count: int | None = None) -> None:
    """Draw the line that tells whether a filter is on, in `slot`.

    Args:
        slot: The container that holds the line.
        loaded: The published data, from `cache.load`.
        count: The incidents that the page counts with the filters of the
            sidebar and its own controls. The count with the filters of the
            sidebar when None.
    """
    view = view_state()
    assert view.filters is not None and view.default_filters is not None
    shown = total = 0
    if not view.unfiltered:
        shown = (
            count_of(cache.tables_of(loaded, view.filters)) if count is None else count
        )
        total = count_of(cache.tables_of(loaded, view.default_filters))
    slot.caption(filter_line(view.unfiltered, shown, total))


def page_lines(loaded: cache.Loaded, *, with_date: bool = True) -> Any:
    """Draw the filter line and the date line under the title of a page.

    The date line is left out when the revision has no date, and on the
    Overview, whose footer gives the revision and its date.

    Args:
        loaded: The published data, from `cache.load`.
        with_date: Whether to draw the date line.

    Returns:
        The container of the filter line, for a page that counts with its own
        controls and draws the line again with `show_filter_line`.
    """
    slot = st.empty()
    show_filter_line(slot, loaded)
    if with_date and loaded.revision_date:
        st.caption(data_line(loaded.revision_date))
    return slot


def incident_table(
    lines: pd.DataFrame,
    link_sources: list[str],
    with_place: bool = False,
    columns: Sequence[str] | None = None,
    **options: Any,
) -> Any:
    """Draw a table of incident lines, with the columns of the Events table or some of them.

    Args:
        lines: Incident lines, from `incident_lines`.
        link_sources: The sources that have a link column, from `Shown`.
        with_place: True to add the Place column after the Country column. It has
            no effect when `columns` is given.
        columns: The columns to draw, in this order, or None for all of them in
            the order of the Events table.
        **options: More arguments of `st.dataframe`, such as `key` or `on_select`.

    Returns:
        What `st.dataframe` returns.
    """
    shown = [
        "date",
        "end_date",
        "country_names",
        *(["place"] if with_place else []),
        "domain_label",
        "category_label",
        "title",
        "status_label",
        "drone_presence_label",
        "attribution_label",
        "actor_names",
        "attributed_by_label",
        *[f"link_{name}" for name in link_sources],
    ]
    if columns is not None:
        shown = list(columns)
    config: dict[str, Any] = {
        "date": st.column_config.DateColumn(gettext("Date"), format="YYYY-MM-DD"),
        "end_date": st.column_config.DateColumn(
            gettext("End date"), format="YYYY-MM-DD"
        ),
        "country_names": gettext("Country"),
        "place": gettext("Place"),
        "domain_label": gettext("Domain"),
        "category_label": gettext("Category"),
        "title": st.column_config.TextColumn(gettext("What"), width="large"),
        "status_label": gettext("Status"),
        "drone_presence_label": gettext("Drone presence"),
        "attribution_label": gettext("Attribution"),
        "actor_names": gettext("Actors"),
        "attributed_by_label": gettext("Attributed by"),
        **{
            f"link_{name}": st.column_config.LinkColumn(
                cache.SOURCE_NAMES[name], display_text=gettext("Open")
            )
            for name in link_sources
        },
    }
    return st.dataframe(
        lines[shown],
        hide_index=True,
        placeholder="",
        column_config={name: config[name] for name in shown},
        **options,
    )


def domain_mix_card(
    heading: str, in_domain: pd.DataFrame, theme: Theme, level: Literal[2, 3]
) -> None:
    """Draw the card of the domain bars: its heading, the chart and its caption.

    The Overview and the Countries affected page both draw it, so the caption
    that says why the bars can add up to more than the incidents is one text.

    Args:
        heading: The heading of the card.
        in_domain: The memberships of the domains, `Shown.in_domain`.
        theme: The theme of the chart.
        level: The level of the heading, as for `chart_card`.
    """
    with chart_card(heading, level=level):
        st.plotly_chart(
            cache.domain_mix_chart(in_domain, theme, session_language()),
            config=CHART_CONFIG,
        )
        st.caption(
            gettext(
                "An incident in two domains counts in both, so the bars can add up "
                "to more than the incidents."
            )
        )
