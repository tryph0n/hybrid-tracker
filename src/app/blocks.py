"""The blocks that the chart sections share."""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, NamedTuple
from urllib.parse import parse_qs

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from app import cache, language
from app.filter_query import view_query
from app.language import session_language
from app.page_controls import RESET_ICON, WHERE_ALL, WHERE_KEY, reset_filters
from app.state import TOKEN_PARAM, ViewState, next_link_token, view_state
from tracker.display import formats
from tracker.display.actors import LEVELS, with_no_state_row
from tracker.display.basemap import CreditLink
from tracker.display.chart_tables import domain_table, timeline_table
from tracker.display.charts import Theme, chart_config, static_url
from tracker.display.design import page_theme
from tracker.display.i18n import LazyString, gettext
from tracker.display.labels import (
    ATTRIBUTION_HEADERS,
    ATTRIBUTION_LABELS,
    FIELD_LABELS,
    SOURCE_NAMES,
)
from tracker.display.pages import LIST_ALL_LABEL, RANK_COUNTRIES_LABEL
from tracker.display.texts import (
    ChartNotes,
    approximate_help,
    data_line,
    domain_mix_alt,
    domain_note_text,
    domain_table_alt,
    domain_table_label,
    filter_line,
    place_help,
    sideways_note,
    stop_texts,
    timeline_table_alt,
    timeline_table_label,
    timeline_table_note,
    where_label,
)
from tracker.display.views import (
    PANEL_WORDS,
    DomainNote,
    Shown,
    SourceStop,
    Tables,
    WhereSplit,
    date_texts,
)

if TYPE_CHECKING:
    from pandas.io.formats.style import Styler
    from streamlit.elements.lib.column_types import ColumnConfig

TEXT_WIDTH = 680
"""The width in pixels of each line of text on the pages of prose.

About 80 characters or fewer per line, the limit of WCAG 2.2 1.4.8 (AAA). Streamlit
caps a width in pixels at the width of its parent, so a narrow window is unchanged.
Each call gets the width as an argument. A page cannot replace `st.markdown` for its
own run, because every session shares the module `st`.
"""

PHONE_COLUMNS = 5
"""The most columns of a chart table that a phone shows whole: the text and four counts.

At a width of 390 px, the edge of the table can fall right after a column. Nothing
then shows that there are more: Streamlit draws no scrollbar.
"""

LINE_RESET_KEY = "line_reset_filters"
"""The key of the Reset filters button next to the filter line."""

OVERVIEW_ICON = ":material/home:"
"""The icon of a link that opens the Overview page."""

LIST_ICON = ":material/list:"
"""The icon of a link that opens a list of incidents."""

RANK_ICON = ":material/leaderboard:"
"""The icon of a link that opens the Countries affected page."""

MAP_ICON = ":material/map:"
"""The icon of a link that opens the Geography page."""

ACTORS_ICON = ":material/groups:"
"""The icon of a link that opens the Actors page."""

DATA_ICON = ":material/dataset:"
"""The icon of a link that opens the Data and method page."""

CREDITS_ICON = ":material/copyright:"
"""The icon of a link that opens the Credits page."""

ABOUT_ICON = ":material/info:"
"""The icon of a link that opens the About page."""

PRIVACY_ICON = ":material/shield:"
"""The icon of a link that opens the Data and privacy page."""


def view_params(view: ViewState, query: str | None = None) -> dict[str, list[str]]:
    """Return the query parameters of a link from one page to another.

    A link opened in a new tab starts a session that takes the filters from the
    address only, so the link carries them. `lang` goes along only when the
    address of the view holds it, so that the filters and the language stay the
    same from page to page.

    Args:
        view: The view state of the page.
        query: The query string of the filters, as `share_query` gives it. The
            query of the view when None.
    """
    params = parse_qs(view.query if query is None else query, keep_blank_values=True)
    if language.PARAM in st.query_params:
        params[language.PARAM] = [view.language]
    return params


class WherePart(NamedTuple):
    """One part of the split: its tile, whose label is also the label of its link."""

    code: str
    """The code of the place filter of the Incidents page."""

    label: str
    """The label of the tile and of its link, in the words of the split line."""

    help: str
    """The help of the tile, the same on every page that draws the part."""

    incidents: int
    """The incidents of the part."""


def where_parts(split: WhereSplit) -> list[WherePart]:
    """Return the code, the label, the help and the count of each part of the split.

    The order is the one of the split line and of the place filter of the Incidents
    page: all, at a place, in a country only, with no country. A part with no
    incident is left out, because a link to an empty list shows only a message.
    The "all" part stays: a page stops before its sections when no incident is
    left. A label uses the words of the split line, so "at sea only" when every
    incident with no country is at sea. The link of a tile has the label of its
    tile.

    Args:
        split: The counts from `where_split`.
    """
    parts = [
        WherePart(
            WHERE_ALL, str(LIST_ALL_LABEL), place_help("all", False), split.total
        ),
        WherePart(
            "located",
            where_label("located", split.at_sea),
            place_help("located", False),
            split.located,
        ),
        WherePart(
            "country",
            where_label("country", split.at_sea),
            place_help("country", False),
            split.countries_only,
        ),
        WherePart(
            "none",
            where_label("none", split.at_sea),
            place_help("none", split.at_sea),
            split.no_country,
        ),
    ]
    return [part for part in parts if part.code == WHERE_ALL or part.incidents]


@dataclass(frozen=True)
class TileLink:
    """The link of a tile or block: a `st.page_link`, with or without filters to set."""

    page: st.Page
    """The page that the link opens."""

    label: str
    """The text of the link."""

    icon: str
    """The icon of the link."""

    params: dict[str, list[str]]
    """The query parameters of the link."""


def place_link(
    label: str, incidents_page: st.Page, params: dict[str, list[str]], code: str
) -> TileLink:
    """Return the link that opens the Incidents page on one part of the incidents.

    Args:
        label: The label of the list, one for each list.
        incidents_page: The Incidents page.
        params: The query parameters of the links, as `view_params` gives them.
        code: The code of the place filter: `where` in the address.
    """
    return TileLink(incidents_page, label, LIST_ICON, {**params, WHERE_KEY: [code]})


def filter_link(
    label: str, incidents_page: st.Page, changes: Mapping[str, str | list[str]]
) -> TileLink:
    """Return the link that opens the Incidents page with the filters of the view and these changes.

    The address holds the filters in the form that the sidebar writes back
    (`share_query`), `where=all` and a token that this session has not used, so
    a plain click sets the filters (`state.use_link_token`) and the page does not
    change the address on its first run. A link that opens in a new tab starts a
    session that sets the same filters from the address.

    Args:
        label: The label of the list, one for each list.
        incidents_page: The Incidents page.
        changes: The filters to set, by the key of their widget in the sidebar,
            for example `{"countries": ["FR"]}` or `{"period": "30d"}`. A filter
            that it does not name keeps the value of the view.
    """
    view = view_state()
    params = view_params(view, view_query({**view.values, **changes}, view.published))
    params[TOKEN_PARAM] = [next_link_token()]
    return place_link(label, incidents_page, params, WHERE_ALL)


def base_path() -> str:
    """The `server.baseUrlPath` option of the server."""
    return str(st.get_option("server.baseUrlPath") or "")


def static_file_url(name: str) -> str:
    """The URL of a file of `src/static/`, with the base path of the server.

    Args:
        name: The name of the file.
    """
    return static_url(name, base_path())


def chart_theme(dark: bool) -> Theme:
    """The chart theme of a page theme, with the page colours of `.streamlit/config.toml`.

    The theme is an argument, not read here, because the warm-up runs with no session.

    Args:
        dark: True for the dark theme, False for the light one.
    """
    return page_theme(dark)


def session_theme() -> Theme:
    """The chart theme of the session: dark when the page theme is dark, else light."""
    return chart_theme(st.context.theme.type == "dark")


def incidents_bar(incidents: int, theme: Theme) -> "ColumnConfig":
    """Configure a column of counts as text and a bar.

    The count tables of the Overview and of the Actors page share the scale of
    the bars: a count over the incidents of the selection, in the text colour of
    the theme. The scale ends at 1 or more, because Streamlit shows an error in
    each cell when the end equals the start.

    Args:
        incidents: The incidents of the selection, the end of the scale.
        theme: The theme of the session.

    Returns:
        The column configuration for `st.dataframe`.
    """
    return st.column_config.ProgressColumn(
        gettext("Incidents"),
        format=formats.count_format(),
        min_value=0,
        max_value=max(incidents, 1),
        color=theme.ink,
    )


def state_rows(shown: Shown, key: cache.StateKey, limit: int | None) -> pd.DataFrame:
    """Return the rows of the table of the states named: the states and "No state named".

    The Overview and the Actors page both call it, so the two tables read the
    same. The states come from `cache.top_states_of`, which holds every state
    for each filter state, whatever the limit.

    Args:
        shown: The tables of the filter state.
        key: The key of the filter state, from `cache.state_key`.
        limit: The most rows, or None for every state and the row.

    Returns:
        A new frame, from `with_no_state_row`.
    """
    return with_no_state_row(
        cache.top_states_of(shown.rows, key),
        cache.no_state_named_of(shown.rows, key).incidents,
        limit,
        gettext("No state named"),
    )


def states_table(top: pd.DataFrame, incidents: int, theme: Theme) -> None:
    """Draw the table of the states named by the sources, the same on every page that has it.

    The Overview and the Actors page call it, so the two tables have the same
    columns, bars and formats. Each page draws its own heading.

    Args:
        top: The rows, from `with_no_state_row`: the columns `state`,
            `incidents`, one for each of `LEVELS` and `origin_only`.
        incidents: The incidents of the selection, the end of the scale of the bars.
        theme: The theme of the session.
    """
    data_table(
        top[["state", "incidents", *LEVELS, "origin_only"]],
        alt=gettext("States named by the sources, with the incidents at each level"),
        hide_index=True,
        placeholder="",
        column_config={
            "state": st.column_config.TextColumn(
                gettext("State"), width="medium", pinned=True
            ),
            "incidents": incidents_bar(incidents, theme),
            **{
                level: st.column_config.NumberColumn(
                    str(ATTRIBUTION_HEADERS[level]),
                    help=str(ATTRIBUTION_LABELS[level]),
                    format=formats.count_format(),
                )
                for level in LEVELS
            },
            "origin_only": st.column_config.NumberColumn(
                gettext("Origin of the group only"),
                help=gettext(
                    "The incidents in which every row that names the state names "
                    "it only as the country of origin of the group."
                ),
                format=formats.count_format(),
            ),
        },
    )


def list_all_link(incidents_page: st.Page, params: dict[str, list[str]]) -> TileLink:
    """Return the link "All incidents", the same on every page that has it."""
    return place_link(str(LIST_ALL_LABEL), incidents_page, params, WHERE_ALL)


def rank_countries_link(
    countries_page: st.Page, params: dict[str, list[str]]
) -> TileLink:
    """Return the link "Rank countries" to the Countries affected page."""
    return TileLink(countries_page, str(RANK_COUNTRIES_LABEL), RANK_ICON, params)


def draw_link(link: TileLink, *, stretch: bool = False) -> None:
    """Draw a tile or block link: a page link.

    Args:
        link: The link to draw.
        stretch: True to give the link the width of its container.
    """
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

    value: str
    """The figure, as the tile shows it, from `formats.number` or `formats.share`.

    Text and not a number: Streamlit writes a number with no group mark, and the
    type check refuses a number here.
    """

    help: str
    """The help text of the figure, shown on its help icon: every tile has one."""

    change: str | None = None
    """The change of the figure, shown under it, from `formats.number`.

    Streamlit takes the arrow from the text: "-" gives the down arrow and "0"
    gives none, which is what `formats.number` writes.

    `tile_row` draws every change grey, whatever its sign, because a colour
    would judge a change that the page only states.
    """

    change_description: str | None = None
    """The base period of the change, shown under its number. None for no text."""

    note: str = ""
    """The words under the figure and its change, drawn in the same element as
    the figure so that the spread container keeps them together. Empty for none."""

    link: TileLink | None = None
    """The link under the figure."""


TILE_COLUMNS = 4
"""The most columns of a row of tiles: the longest rows of the site have four."""

TILE_MIN_WIDTH = 190
"""The narrowest column of a row of tiles, in pixels.

No label, value or link of a tile is cut at that width, in English and in French.
Four columns still fit in a window of 1280 px with the sidebar open, where the
page has 810 px beside the scroll bar.

Streamlit cuts a label, a link and the description of a change that are too long,
and has no option to wrap them. At this width a label has about 136 px beside its
help icon and a link about 118 px beside its icon. A longer text goes in a caption,
which wraps, or it gets shorter words.
"""


def tile_row(tiles: Sequence[Tile]) -> None:
    """Draw a row of tiles: the one form of every figure and count tile.

    The row is a grid of at most four columns, none narrower than
    `TILE_MIN_WIDTH`, so it wraps one column at a time on a narrow screen. A row
    of fewer than four tiles keeps the column width of a row of four. Each tile
    is one bordered cell that holds one container with no border, as high as the
    cell, that spreads its elements: the figure at the top, with the base period
    of its change and its note in captions close under it, and its link at the
    bottom. The links of a row then sit at one level, whatever the lines under a
    figure. A tile with no link keeps its figure at the top, because a single
    element of a spread container sits at the top. The figure has no border of
    its own, because a frame in a cell draws two borders. The tiles set no
    colour, so the theme colours apply, and every change is grey, whatever its
    sign.

    Args:
        tiles: The tiles of the row, in order.
    """
    grid = st.grid(TILE_COLUMNS, min_column_width=TILE_MIN_WIDTH, border=True)
    for tile in tiles:
        with (
            grid.cell(),
            st.container(
                border=False, height="stretch", vertical_alignment="distribute"
            ),
        ):
            with st.container(border=False, gap="xxsmall"):
                st.metric(
                    tile.label,
                    tile.value,
                    delta=tile.change,
                    delta_color="off",
                    help=tile.help,
                )
                if tile.change_description:
                    st.caption(tile.change_description)
                if tile.note:
                    st.caption(tile.note)
            if tile.link:
                draw_link(tile.link, stretch=True)


def count_tiles(
    incidents_page: st.Page,
    params: dict[str, list[str]],
    tiles: list[WherePart],
) -> None:
    """Draw a row of count tiles, each with the link that opens its list.

    A tile is a cell of the tile row (`tile_row`) with the count, a label and the
    link that names its list with the label of the tile. The row wraps onto more
    rows on a narrow screen. The count is written as the split line writes it.

    Args:
        incidents_page: The Incidents page.
        params: The query parameters of the links, as `view_params` gives them.
        tiles: The parts of the split to draw, from `where_parts`.
    """
    tile_row(
        [
            Tile(
                part.label,
                formats.number(part.incidents),
                help=part.help,
                link=place_link(part.label, incidents_page, params, part.code),
            )
            for part in tiles
        ]
    )


def small(text: str) -> str:
    """Return markdown that draws a text small, with the contrast that a link needs.

    `st.caption` draws at 60% opacity, which puts the colour of a link under 4.5:1
    (WCAG 2.2, 1.4.3), so a text that holds a link is not a caption. A text with no
    link can stay one. The directive does not span a list: wrap each item. An unbalanced
    `[` or `]` in the text breaks the directive: escape it, or write it as `%5B` or
    `%5D` in a URL.

    Args:
        text: Markdown text.
    """
    return f":small[{text}]"


def map_credit(links: Iterable[CreditLink]) -> None:
    """Show the credit of the tiles of the map right under it.

    The credit control of the map folds after a pan, so this credit stays in view.

    Args:
        links: The links of the credit, from `basemap.Basemap.credit`.
    """
    st.markdown(small(" ".join(f"[{link.text}]({link.url})" for link in links)))


@contextmanager
def chart_card(
    heading: str, level: Literal[2, 3], anchor: str | None = None
) -> Iterator[None]:
    """Open the card of a chart: one bordered block that holds the heading first.

    Draw inside it, in this order: the toggle and its key, the chart, its credit,
    its note, its captions, its link and its help blocks. The note is body text
    (`st.markdown`) with no frame, because a frame in a frame draws two borders.
    A table is never drawn inside a card, because a table draws its own frame.

    Args:
        heading: The heading of the chart.
        level: 2 when the chart is a section of the page (`st.header`), 3 when it
            is a sub-section of a section (`st.subheader`).
        anchor: A fixed anchor for the heading, or None for the anchor that
            Streamlit makes from the text.
    """
    with st.container(border=True):
        if level == 2:
            st.header(heading, anchor=anchor)
        else:
            st.subheader(heading, anchor=anchor)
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


def stops_note(stops: list[SourceStop]) -> None:
    """Draw the note of the sources that stop before the period, one paragraph for each."""
    chart_note("\n\n".join(stop_texts(stops)))


def shown_or_message(tables: Tables) -> Shown | None:
    """Return the tables to draw, or draw the message that no incident matches and return `None`.

    The message and the notes of the stops come from here for every page that
    needs incidents, so the pages do not drift. The page returns when it gets
    `None`: no page ends the run, because the entry point draws the footer
    after the page.

    Args:
        tables: The tables of the filter state, from `cache.tables_of` or `cache.tables_at`.
    """
    if tables.shown is not None:
        return tables.shown
    st.info(gettext("No incident matches these filters."))
    if tables.stops:
        stops_note(tables.stops)
    return None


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


def show_reset_button() -> None:
    """Draw the button that does what "Reset filters" of the sidebar does.

    It shows when a filter is on, the state in which the sidebar button is
    enabled, so that a visitor with the sidebar closed can remove the filters.
    It is drawn once in each run: the key of a button cannot be drawn twice.
    """
    view = view_state()
    if not view.unfiltered:
        st.button(
            gettext("Reset filters"),
            key=LINE_RESET_KEY,
            type="tertiary",
            icon=RESET_ICON,
            on_click=reset_filters,
            args=(view.published,),
        )


def page_lines(loaded: cache.Loaded, *, with_date: bool = True) -> Any:
    """Draw the filter line and the date line under the title of a page.

    The date line is left out when the revision has no date, and on the
    Overview, whose footer gives the revision and its date.

    Args:
        loaded: The published data, from `cache.load`.
        with_date: Whether to draw the date line.

    Returns:
        The slot of the filter line, for a page that counts with its own
        controls and draws the line again with `show_filter_line`.
    """
    with st.container(horizontal=True, vertical_alignment="center"):
        slot = st.empty()
        show_filter_line(slot, loaded)
        show_reset_button()
    if with_date and loaded.revision_date:
        st.caption(data_line(loaded.revision_date))
    return slot


INCIDENT_FIELDS = {
    **{column: column for column in ("date", "end_date", "place", "title")},
    **{label: published for published, label in PANEL_WORDS.items()},
    "attributed_by_label": "attributed_by",
}
"""The published column that each column of `incident_table` shows."""


def incident_table(
    lines: pd.DataFrame,
    link_sources: list[str],
    alt: str,
    with_place: bool = False,
    columns: Sequence[str] | None = None,
    column_order: Sequence[str] | None = None,
    pin_date: bool = False,
    **options: Any,
) -> Any:
    """Draw a table of incident lines, with the columns of the Incidents table or some of them.

    Args:
        lines: Incident lines, from `incident_lines`. The Date and End date columns show the
            text of the date at its precision (`date_texts`); the lines keep the dates.
        link_sources: The sources that have a link column, from `Shown`.
        alt: The accessible name of the table: what it lists.
        with_place: True to add the Place column after the Country column. It has
            no effect when `columns` is given.
        columns: The columns to draw, in this order, or None for all of them in
            the order of the Incidents table. The data of the table holds only these.
        column_order: The columns to show, in this order, among those of the data.
            The others stay in the data of the table and in its column menu;
            `columns` cuts them from the data instead.
        pin_date: True to pin the Date column, so it stays in view when the
            table scrolls sideways.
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
        column: str(FIELD_LABELS[published])
        for column, published in INCIDENT_FIELDS.items()
    }
    help_text = approximate_help()
    config |= {
        "date": st.column_config.TextColumn(
            config["date"], pinned=pin_date, help=help_text
        ),
        "end_date": st.column_config.TextColumn(config["end_date"], help=help_text),
        "title": st.column_config.TextColumn(config["title"], width="large"),
        **{
            f"link_{name}": st.column_config.LinkColumn(
                SOURCE_NAMES[name], display_text=gettext("Open")
            )
            for name in link_sources
        },
    }
    texts = {
        column: date_texts(lines[column], lines["date_precision"])
        for column in ("date", "end_date")
        if column in shown
    }
    return data_table(
        lines[shown].assign(**texts),
        alt=alt,
        hide_index=True,
        placeholder="",
        column_config={name: config[name] for name in shown},
        column_order=column_order,
        **options,
    )


def data_table(data: "pd.DataFrame | Styler", *, alt: str, **options: Any) -> Any:
    """Draw a table with `st.dataframe`, under a space that its toolbar can cover.

    The toolbar of `st.dataframe` lies over the end of the element above the
    table, and a touch screen always shows it. Without the space it hides the
    end of a text there. Each table of the app that has a toolbar goes through
    this function, so no caller has to think of the space.

    Streamlit drops the pins of a table when its pinned columns take more than
    60 % of its width: give a pinned column no large `width`.

    Args:
        data: The table, or its `Styler` when it writes the text of the cells.
        alt: The accessible name of the table: what it lists.
        **options: More arguments of `st.dataframe`, such as `column_config`.

    Returns:
        What `st.dataframe` returns.
    """
    st.space("xsmall")
    return st.dataframe(data, alt=alt, **options)


def count_table(table: pd.DataFrame, alt: str) -> None:
    """Draw a table of counts: its first column is text, pinned, and an empty cell is blank.

    Args:
        table: The table, with the labels of the page as the names of its columns.
        alt: The accessible name of the table.
    """
    label, *numbers = table.columns
    data_table(
        table,
        alt=alt,
        hide_index=True,
        placeholder="",
        column_config={
            label: st.column_config.TextColumn(pinned=True),
            **{
                name: st.column_config.NumberColumn(format=formats.count_format())
                for name in numbers
            },
        },
    )


def chart_table(table: pd.DataFrame, alt: str, caption: str = "") -> None:
    """Draw the table behind a chart, a `count_table`, under its caption.

    A table of more than `PHONE_COLUMNS` columns also says how to see them all.

    Args:
        table: The table, from `tracker.display.chart_tables`.
        alt: The accessible name of the table.
        caption: A caption above the table, or an empty text for none.
    """
    if len(table.columns) > PHONE_COLUMNS:
        caption = f"{caption} {sideways_note()}".lstrip()
    if caption:
        st.caption(caption)
    count_table(table, alt)


def table_box(label: str, key: str) -> DeltaGenerator | None:
    """Draw a closed expander of the default type and return it when the reader has opened it.

    The expander tracks its state, so a closed one runs no code inside it and
    the page computes and sends no table that nobody asked for.

    Args:
        label: The label of the expander.
        key: Its key, so the state stays when the label changes.

    Returns:
        The expander to draw into, or None when it is closed.
    """
    box = st.expander(label, key=key, on_change="rerun")
    return box if box.open else None


def timeline_table_box(
    timeline: pd.DataFrame, weekly: bool, theme: Theme, group: str | None = None
) -> None:
    """Draw the expander with the table of a timeline, under the card of its chart.

    Args:
        timeline: The incidents that the chart draws, `Shown.timeline`.
        weekly: True for weekly bins, False for monthly bins.
        theme: The theme of the session, for the order of the domains.
        group: The country that the table is about, or None for the whole selection.
    """
    if box := table_box(timeline_table_label(weekly), "table_timeline"):
        with box:
            chart_table(
                timeline_table(timeline, weekly, list(theme.colors)),
                timeline_table_alt(weekly, group),
                timeline_table_note(weekly),
            )


def domain_table_box(
    in_domain: pd.DataFrame, theme: Theme, group: str | None = None
) -> None:
    """Draw the expander with the table of the domain bars, under the card of the chart.

    Args:
        in_domain: The memberships of the domains, `Shown.in_domain`.
        theme: The theme of the session, for the order of the domains.
        group: The country that the table is about, or None for the whole selection.
    """
    if box := table_box(domain_table_label(), "table_domains"):
        with box:
            chart_table(
                domain_table(in_domain, list(theme.colors)), domain_table_alt(group)
            )


def domain_mix_card(
    heading: str,
    in_domain: pd.DataFrame,
    theme: Theme,
    level: Literal[2, 3],
    note: DomainNote | None = None,
    group: str | None = None,
) -> None:
    """Draw the card of the domain bars: its heading, the chart, its note and its caption.

    The Overview and the Countries affected page both draw it, so the caption
    that says why the bars can add up to more than the incidents is one text.

    Args:
        heading: The heading of the card.
        in_domain: The memberships of the domains, `Shown.in_domain`.
        theme: The theme of the chart.
        level: The level of the heading, as for `chart_card`.
        note: The facts of the note after the chart, or None for no note.
        group: The country that the bars are about, for the name of the chart, or
            None when they show the whole selection.
    """
    with chart_card(heading, level=level):
        st.plotly_chart(
            cache.domain_mix_chart(in_domain, theme, session_language()),
            config=chart_config(),
            alt=domain_mix_alt(group),
        )
        if note is not None:
            st.markdown(domain_note_text(note))
        st.caption(
            gettext(
                "An incident in two domains counts in both, so the bars can add up "
                "to more than the incidents."
            )
        )
    domain_table_box(in_domain, theme, group)


def column_config(
    labels: Mapping[str, LazyString],
    special: Mapping[str, Callable[[str], Any]] | None = None,
) -> dict[str, Any]:
    """Build the column configuration of a table from the labels of its columns.

    Args:
        labels: The label of each column, by column name.
        special: For a column that needs more than a label, the function that
            builds its configuration from the text of its label.

    Returns:
        One entry for each column of `labels`: the label as text, or the
        configuration that `special` builds.
    """
    special = special or {}
    return {
        name: special[name](str(label)) if name in special else str(label)
        for name, label in labels.items()
    }
