"""The Where section and the countries section of the page."""

import html

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import (
    chart_blocks,
    chart_card,
    chart_config,
    chart_table,
    count_tiles,
    draw_link,
    incident_table,
    map_credit,
    place_link,
    rank_countries_link,
    where_parts,
)
from app.language import session_language
from tracker.addresses import LAYER_PARAM
from tracker.display import charts, formats, gnss_view, layers
from tracker.display.basemap import read_style
from tracker.display.charts import Theme
from tracker.display.i18n import gettext
from tracker.display.pages import MAP_ANCHOR
from tracker.display.steps import map_inputs
from tracker.display.texts import (
    count_title,
    country_only_caption,
    empty_cell_note,
    points_map_alt,
    split_line,
    where_label,
)
from tracker.display.views import (
    BARS_SHOWN,
    Place,
    Shown,
    bars_table,
    country_bars,
    with_no_point,
)
from tracker.sources import gnss_recheck_days

BARS_ALL_KEY = "country_only_all"
LAYER_KEY = "gnss_layer"


def base_path() -> str:
    """The `server.baseUrlPath` option of the server."""
    return str(st.get_option("server.baseUrlPath") or "")


def static_file_url(name: str) -> str:
    """The URL of a file of `src/static/`, with the base path of the server.

    Args:
        name: The name of the file.
    """
    return charts.static_url(name, base_path())


def render_where(
    shown: Shown,
    key: cache.StateKey,
    theme: Theme,
    countries: list[str],
    incidents_page: st.Page,
    incidents_params: dict[str, list[str]],
    layer: gnss_view.LayerPeriod | None = None,
) -> None:
    """Draw the Where section: the points map, the bars of the incidents in a country only and the count tiles of the parts.

    Args:
        shown: The tables of the filter state.
        key: The key of the filter state, from `cache.state_key`.
        theme: The theme of the charts.
        countries: The countries chosen in the sidebar.
        incidents_page: The Incidents page, which the tiles under the split line open.
        incidents_params: The query parameters of the tile links, as `view_params` gives them.
        layer: The GNSS layer of the selected period, or None when the page has none to offer.
    """
    lines = shown.lines
    bars = shown.bars
    st.header(gettext("Where"))
    coverage = cache.coverage_of(shown.listed, key)
    inputs = map_inputs(shown, coverage, theme.dark, session_language())
    located = inputs.located
    split = cache.where_split_of(lines, key)
    st.markdown(split_line(split, with_bars=not bars.counts.empty))
    count_tiles(incidents_page, incidents_params, where_parts(split))

    with chart_card(count_title(split.located, "located"), level=3, anchor=MAP_ANCHOR):
        if inputs.none_note is not None:
            st.info(inputs.none_note)
        else:
            on = layer if layer is not None and layer_controls(theme.dark) else None
            st.plotly_chart(
                cache.points_map(
                    located,
                    shown.in_domain,
                    theme,
                    static_file_url(inputs.base.style_file),
                    inputs.base.number_font,
                    session_language(),
                    (key.revision, on.period) if on else None,
                    map_layer(on, inputs.base.style_file),
                ),
                config=chart_config(),
                alt=points_map_alt(on is not None),
            )
            map_credit(inputs.base.credit)
            if on is not None:
                layer_notes(on)
            st.caption(inputs.approximate)
            draw_link(
                place_link(
                    where_label("located", split.at_sea),
                    incidents_page,
                    incidents_params,
                    "located",
                )
            )
            chart_blocks(inputs.notes)
    if not located.empty:
        render_places(located, shown, key, theme)
    shown_bars = None
    if split.countries_only:
        with chart_card(count_title(split.countries_only, "country"), level=3):
            if not bars.counts.empty:
                shown_bars = bars_shown(bars.counts["code"].nunique())
                st.plotly_chart(
                    cache.country_only_chart(
                        bars.counts, theme, shown_bars, session_language()
                    ),
                    config=chart_config(),
                    alt=gettext(
                        "Bar chart of the incidents per country, by domain, for the "
                        "incidents in a country only"
                    ),
                )
            st.markdown(
                country_only_caption(split.countries_only, bars, countries, shown_bars)
            )
    if shown_bars is not None:
        draw_bars_table(
            country_bars(bars.counts, shown_bars),
            list(theme.colors),
            shown.by_country,
        )


def map_layer(
    layer: gnss_view.LayerPeriod | None, style_file: str
) -> charts.GnssLayer | None:
    """The layer for the figure of the map, or None when there is no layer to draw.

    Args:
        layer: The layer of the selected period, or None.
        style_file: The name of the style file of the basemap.
    """
    if layer is None:
        return None
    return charts.GnssLayer(
        layer.rows,
        static_file_url(layer.shapes.small),
        static_file_url(layer.shapes.larger),
        read_style(style_file),
    )


def layer_toggle() -> bool:
    """Draw the toggle of the GNSS layer and return its state.

    A session with no value for the toggle starts it from the address: a link
    opens the map with the layer on when `layer` names it. The address then
    follows the toggle: the toggle adds or removes only its own name among the
    names of the address, so the other layers keep theirs. The address is written
    only when it differs, because a write drops the anchor of the address.
    """
    if LAYER_KEY not in st.session_state:
        st.session_state[LAYER_KEY] = layers.GNSS in layers.requested(
            st.query_params.get_all(LAYER_PARAM)
        )
    on = st.toggle(gettext("Show GNSS interference"), key=LAYER_KEY)
    wanted = layers.requested(st.query_params.get_all(LAYER_PARAM))
    if on and layers.GNSS not in wanted:
        wanted.append(layers.GNSS)
    elif not on and layers.GNSS in wanted:
        wanted.remove(layers.GNSS)
    if st.query_params.get_all(LAYER_PARAM) != wanted:
        if wanted:
            st.query_params[LAYER_PARAM] = wanted
        else:
            del st.query_params[LAYER_PARAM]
    return on


def key_entry_html(entry: gnss_view.KeyEntry) -> str:
    """One entry of the key as HTML: its sign and its text, which never part.

    The square has a thin edge in the colour of the text, so it stands out from
    the card in both themes, also the lowest level, whose fill is close to the
    background of the card. The sign of the outline is a hexagon in the colour of
    the outline of the map. The text does not rest on the colour alone. When the
    text wraps, the sign stays on its first line.

    Args:
        entry: An entry of `gnss_view.key_entries`.
    """
    if entry.fill is not None:
        sign = (
            '<span style="width:1em;height:1em;box-sizing:border-box;'
            f"background:{entry.fill};border:1px solid currentColor;"
            'flex:none;margin-top:calc((1lh - 1em) / 2)"></span>'
        )
    else:
        sign = (
            f'<span aria-hidden="true" style="color:{entry.outline};flex:none;'
            f'-webkit-text-stroke:0.12em {entry.outline}">\u2b21</span>'
        )
    return (
        '<span style="display:inline-flex;align-items:flex-start;gap:0.35em;font-size:0.875rem;padding-right:0.25rem">'
        f"{sign}<span>{html.escape(entry.text)}</span></span>"
    )


def layer_controls(dark: bool) -> bool:
    """Draw the toggle of the GNSS layer and, when it is on, the key; return its state.

    The toggle is the first block of the card of the map, under the heading, so
    the reader sees it before the map and the focus reaches it first. The key has
    its own row just under the toggle, so its squares are not read as boxes of the
    toggle and the toggle keeps its place when the key comes. Each entry of the
    key is one block, so a row that is too narrow wraps between entries and never
    between a square and its text.

    Args:
        dark: True for the dark theme, which has its own fills.
    """
    with st.container(gap="xsmall"):
        on = layer_toggle()
        if on:
            with st.container(
                horizontal=True, vertical_alignment="center", gap="xsmall"
            ):
                for entry in gnss_view.key_entries(dark):
                    st.html(key_entry_html(entry), width="content")
    return on


def layer_notes(layer: gnss_view.LayerPeriod) -> None:
    """Draw the text and the warning of the GNSS layer, under the credit of the map.

    Args:
        layer: The layer of the selected period.
    """
    st.markdown(gnss_view.legend(layer))
    st.warning(gnss_view.warning(layer, gnss_recheck_days()))


def bars_shown(countries: int) -> int:
    """The number of bars to draw, with the toggle "Show all" when some are left out.

    The toggle shows only above `BARS_SHOWN` countries. Its label holds the
    count, so it has a fixed key.

    Args:
        countries: The number of countries that have an incident in a country only.
    """
    if countries <= BARS_SHOWN:
        return countries
    everything = st.toggle(
        gettext("Show all %(count)s countries", count=countries), key=BARS_ALL_KEY
    )
    return countries if everything else BARS_SHOWN


def draw_bars_table(
    bars: pd.DataFrame, domains: list[str], by_country: pd.DataFrame
) -> None:
    """Draw the table of the counts under the card of the bars.

    Args:
        bars: The result of `country_bars`.
        domains: The domains in the order of the legend.
        by_country: `Shown.by_country`, for the column of all the incidents.
    """
    chart_table(
        bars_table(bars, domains, by_country),
        gettext("Incidents in a country only, per country and domain"),
        empty_cell_note(),
    )


def place_labels(found: list[Place]) -> list[str]:
    """The name of each place in the selector: its place text and its count.

    The place text is the one of the newest incident, or the coordinates when it
    has none. A label that two places share gets the coordinates, so that each
    entry names one place.
    """
    labels = []
    for place in found:
        names = place.incidents["place"].dropna()
        name = str(names.iloc[0]) if len(names) else f"{place.lat}, {place.lon}"
        labels.append(f"{name} ({formats.number(place.count)})")
    return [
        f"{label}, {place.lat}, {place.lon}" if labels.count(label) > 1 else label
        for label, place in zip(labels, found, strict=True)
    ]


def render_places(
    located: pd.DataFrame, shown: Shown, key: cache.StateKey, theme: Theme
) -> None:
    """Draw the selector of the places with several incidents and their table.

    The map cannot select a point that `AppTest` can drive, and a selector serves
    keyboard users, so the incidents of a place are listed through it.

    Args:
        located: The incident lines with a point.
        shown: The tables of the filter state.
        key: The key of the filter state, from `cache.state_key`.
        theme: The theme of the charts.
    """
    several = cache.places_of(located, shown.in_domain, key, tuple(theme.colors))
    if not several:
        return
    labels = place_labels(several)
    chosen = st.selectbox(
        gettext("List the incidents of a place with several incidents"),
        range(len(several)),
        format_func=lambda n: labels[n],
        index=None,
        placeholder=gettext("Choose a place"),
    )
    if chosen is not None:
        incident_table(
            several[chosen].incidents,
            shown.link_sources,
            gettext("Incidents at the chosen place"),
        )


def render_countries(
    shown: Shown,
    theme: Theme,
    countries_page: st.Page,
    countries_params: dict[str, list[str]],
) -> None:
    """Draw the countries section: the map, its note and the link to the ranking.

    Args:
        shown: The tables of the filter state.
        theme: The theme of the charts.
        countries_page: The Countries affected page, which the link under the note opens.
        countries_params: The query parameters of that link.
    """
    url = static_file_url(charts.COUNTRY_MAP["file"])
    with chart_card(gettext("Incidents per country"), level=2):
        st.plotly_chart(
            cache.countries_map(
                with_no_point(shown.by_country, shown.bars),
                theme,
                url,
                session_language(),
            ),
            config=charts.countries_map_config(base_path()),
            alt=gettext(
                "Map of the incidents per country, states of the European list only"
            ),
        )
        st.markdown(
            gettext(
                "Incidents per country, states of the European list only. An "
                "incident counts once in each country that one of its sources "
                "gives it."
            )
        )
        draw_link(rank_countries_link(countries_page, countries_params))
