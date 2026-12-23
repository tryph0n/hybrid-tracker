"""The blocks that the chart sections share."""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, NamedTuple
from urllib.parse import parse_qs

import pandas as pd
import streamlit as st

from app import cache, language
from app.filter_query import view_query
from app.language import session_language
from app.state import TOKEN_PARAM, next_link_token, view_state
from tracker.display import formats, i18n
from tracker.display.actors import with_no_state_row
from tracker.display.basemap import CreditLink
from tracker.display.charts import Theme
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import ATTRIBUTION_LABELS, FIELD_LABELS
from tracker.display.texts import (
    ChartNotes,
    approximate_help,
    data_line,
    filter_line,
    place_help,
    stop_text,
    where_label,
)
from tracker.display.views import (
    PANEL_WORDS,
    Shown,
    SourceStop,
    Tables,
    WhereSplit,
    date_texts,
)
from tracker.sources import SOURCES

if TYPE_CHECKING:
    from streamlit.elements.lib.column_types import ColumnConfig

TEXT_WIDTH = 680
"""The width in pixels of each line of text on the pages of prose.

About 80 characters or fewer per line, the limit of WCAG 2.2 1.4.8 (AAA). Streamlit
caps a width in pixels at the width of its parent, so a narrow window is unchanged.
"""


def chart_config() -> dict[str, Any]:
    """Return the Plotly config of each chart, in the language of the page.

    An English page gets no locale. Another language gets the month and day names
    and the number marks of `tracker.display.formats`, as the `locales` setting of
    plotly.js. Plotly takes the default `separators` of a figure from the marks, so
    no figure sets them. The config goes in the call, not in the cached figure,
    because the cache gives one figure to the sessions of every language.

    Returns:
        A new dict for the `config` of `st.plotly_chart`.
    """
    config: dict[str, Any] = {"scrollZoom": False}
    code = i18n.current_language()
    if code != i18n.DEFAULT_LANGUAGE:
        config["locale"] = code
        config["locales"] = {
            code: {
                "format": {
                    "months": formats.month_names(),
                    "shortMonths": formats.month_names(abbreviated=True),
                    "days": formats.day_names(),
                    "shortDays": formats.day_names(abbreviated=True),
                    "decimal": formats.decimal_mark(),
                    "thousands": formats.group_separator(),
                }
            }
        }
    return config


WHERE_KEY = "where"
"""The address parameter and the widget key of the filter by place of the Events page."""

WHERE_ALL = "all"
"""The code of the place filter that keeps every incident."""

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

LIST_ALL_LABEL = lazy_gettext("All incidents")
"""The label of every link that opens the list of all the incidents."""

AUTHORITY_LABEL = lazy_gettext("By an authority")
"""The label of every link that opens the incidents attributed by an authority."""

EVENTS_PATH = "events"
"""The address path of the Events page."""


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


class WherePart(NamedTuple):
    """One part of the split: its tile, whose label is also the label of its link."""

    code: str
    """The code of the place filter of the Events page."""

    label: str
    """The label of the tile and of its link, in the words of the split line."""

    help: str
    """The help of the tile, the same on every page that draws the part."""

    incidents: int
    """The incidents of the part."""


def where_parts(split: WhereSplit) -> list[WherePart]:
    """Return the code, the label, the help and the count of each part of the split.

    The order is the one of the split line and of the place filter of the Events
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


def filter_link(
    label: str, events_page: st.Page, changes: Mapping[str, str | list[str]]
) -> TileLink:
    """Return the link that opens the Events page with the filters of the view and these changes.

    The address holds the filters in the form that the sidebar writes back
    (`share_query`), `where=all` and a token that this session has not used, so
    a plain click sets the filters (`state.use_link_token`) and the page does not
    change the address on its first run. A link that opens in a new tab starts a
    session that sets the same filters from the address.

    Args:
        label: The label of the list, one for each list.
        events_page: The Events page.
        changes: The filters to set, by the key of their widget in the sidebar,
            for example `{"countries": ["FR"]}` or `{"period": "30d"}`. A filter
            that it does not name keeps the value of the view.
    """
    view = view_state()
    params = link_params(
        view_query({**view.values, **changes}, view.published),
        view.language,
        language.PARAM in st.query_params,
    )
    params[TOKEN_PARAM] = [next_link_token()]
    return events_link(label, events_page, params, WHERE_ALL)


def incidents_bar(incidents: int, theme: Theme) -> "ColumnConfig":
    """Configure a column of counts as text and a bar.

    The count tables of the Overview and of the Actors page share the scale of
    the bars: a count over the incidents of the selection, in the text colour of
    the theme.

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
            `incidents` and one for each of `LEVELS`.
        incidents: The incidents of the selection, the end of the scale of the bars.
        theme: The theme of the session.
    """
    levels = {
        "official": gettext("Official"),
        "assessed": gettext("Assessed"),
        "claimed": gettext("Claimed"),
    }
    st.dataframe(
        top[["state", "incidents", *levels]],
        hide_index=True,
        placeholder="",
        column_config={
            "state": st.column_config.TextColumn(
                gettext("State"), width="medium", pinned=True
            ),
            "incidents": incidents_bar(incidents, theme),
            **{
                level: st.column_config.NumberColumn(
                    label,
                    help=str(ATTRIBUTION_LABELS[level]),
                    format=formats.count_format(),
                )
                for level, label in levels.items()
            },
        },
    )


def list_all_link(events_page: st.Page, params: dict[str, list[str]]) -> TileLink:
    """Return the link "All incidents", the same on every page that has it."""
    return events_link(str(LIST_ALL_LABEL), events_page, params, WHERE_ALL)


def rank_countries_link(
    countries_page: st.Page, params: dict[str, list[str]]
) -> TileLink:
    """Return the link "Rank the countries" to the Countries affected page."""
    return TileLink(countries_page, gettext("Rank the countries"), RANK_ICON, params)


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
    """The base period of the change, shown next to its number."""

    link: TileLink | None = None
    """The link under the figure."""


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
    holds one container with no border, as high as the cell, that spreads its
    elements: the figure at the top and its link at the bottom. The links of a
    row then sit at one level, whatever the change line under a figure or the
    length of a label. A tile with no link keeps its figure at the top, because
    a single element of a spread container sits at the top. The figure has no
    border of its own, because a frame in a cell draws two borders. The tiles
    set no colour, so the theme colours apply, and every change is grey,
    whatever its sign.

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
    link that names its list with the label of the tile. The row wraps onto more
    rows on a narrow screen. The count is written as the split line writes it.

    Args:
        events_page: The Events page.
        params: The query parameters of the links, as `link_params` gives them.
        tiles: The parts of the split to draw, from `where_parts`.
    """
    tile_row(
        [
            Tile(
                part.label,
                formats.number(part.incidents),
                help=part.help,
                link=events_link(part.label, events_page, params, part.code),
            )
            for part in tiles
        ]
    )


def map_credit(links: Iterable[CreditLink]) -> None:
    """Show the credit of the tiles of the map right under it.

    The credit control of the map folds after a pan, so this caption stays in view.

    Args:
        links: The links of the credit, from `basemap.Basemap.credit`.
    """
    st.caption(" ".join(f"[{link.text}]({link.url})" for link in links))


@contextmanager
def chart_card(
    heading: str, level: Literal[2, 3], anchor: str | None = None
) -> Iterator[None]:
    """Open the card of a chart: one bordered block that holds the heading first.

    Draw inside it, in this order: the toggle, the chart, its credit, its note,
    its captions, its link and its help blocks. The note is body text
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


def stop_texts(stops: list[SourceStop]) -> list[str]:
    """Return the text of each source that stops its data before the period."""
    return [
        stop_text(stop, cache.SHOWN_NAMES[stop.source], SOURCES[stop.source].gap_reason)
        for stop in stops
    ]


def stops_note(stops: list[SourceStop]) -> None:
    """Draw the note of the sources that stop before the period, one paragraph for each."""
    chart_note("\n\n".join(stop_texts(stops)))


def shown_or_message(tables: Tables) -> Shown | None:
    """Return the tables to draw, or draw the message that no event matches and return `None`.

    The message and the notes of the stops come from here for every page that
    needs events, so the pages do not drift. The page returns when it gets
    `None`: no page ends the run, because the entry point draws the footer
    after the page.

    Args:
        tables: The tables of the filter state, from `cache.tables_of` or `cache.tables_at`.
    """
    if tables.shown is not None:
        return tables.shown
    st.info(gettext("No event matches these filters."))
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


INCIDENT_FIELDS = {
    **{column: column for column in ("date", "end_date", "place", "title")},
    **{label: published for published, label in PANEL_WORDS.items()},
    "attributed_by_label": "attributed_by",
}
"""The published column that each column of `incident_table` shows."""


def incident_table(
    lines: pd.DataFrame,
    link_sources: list[str],
    with_place: bool = False,
    columns: Sequence[str] | None = None,
    column_order: Sequence[str] | None = None,
    pin_date: bool = False,
    **options: Any,
) -> Any:
    """Draw a table of incident lines, with the columns of the Events table or some of them.

    Args:
        lines: Incident lines, from `incident_lines`. The Date and End date columns show the
            text of the date at its precision (`date_texts`); the lines keep the dates.
        link_sources: The sources that have a link column, from `Shown`.
        with_place: True to add the Place column after the Country column. It has
            no effect when `columns` is given.
        columns: The columns to draw, in this order, or None for all of them in
            the order of the Events table. The data of the table holds only these.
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
                cache.SOURCE_NAMES[name], display_text=gettext("Open")
            )
            for name in link_sources
        },
    }
    texts = {
        column: date_texts(lines[column], lines["date_precision"])
        for column in ("date", "end_date")
        if column in shown
    }
    return st.dataframe(
        lines[shown].assign(**texts),
        hide_index=True,
        placeholder="",
        column_config={name: config[name] for name in shown},
        column_order=column_order,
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
            config=chart_config(),
        )
        st.caption(
            gettext(
                "An incident in two domains counts in both, so the bars can add up "
                "to more than the incidents."
            )
        )
