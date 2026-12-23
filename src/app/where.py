"""The Where section and the countries section of the page."""

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import (
    chart_blocks,
    chart_card,
    chart_config,
    count_tiles,
    draw_link,
    incident_table,
    map_credit,
    rank_countries_link,
    where_parts,
)
from app.language import session_language
from tracker.display import charts, formats
from tracker.display.basemap import basemap
from tracker.display.charts import Theme
from tracker.display.i18n import gettext
from tracker.display.labels import SHOWN_NAMES
from tracker.display.texts import (
    approximate_help,
    count_title,
    country_only_caption,
    map_notes,
    split_line,
)
from tracker.display.views import (
    BARS_SHOWN,
    Place,
    Shown,
    bars_table,
    country_bars,
    has_point,
)

BARS_ALL_KEY = "country_only_all"


def static_file_url(name: str) -> str:
    """The URL of a file of `src/static/`, with the base path of the server.

    Args:
        name: The name of the file.
    """
    return charts.static_url(name, str(st.get_option("server.baseUrlPath") or ""))


def render_where(
    shown: Shown,
    key: cache.StateKey,
    theme: Theme,
    countries: list[str],
    events_page: st.Page,
    events_params: dict[str, list[str]],
) -> None:
    """Draw the Where section: the points map, the bars of the incidents in a country only and the count tiles of the parts.

    Args:
        shown: The tables of the filter state.
        key: The key of the filter state, from `cache.state_key`.
        theme: The theme of the charts.
        countries: The countries chosen in the sidebar.
        events_page: The Events page, which the tiles under the split line open.
        events_params: The query parameters of the tile links, as `view_params` gives them.
    """
    lines = shown.lines
    bars = shown.bars
    st.header(gettext("Where"))
    located = lines[has_point(lines)]
    coverage = cache.coverage_of(shown.listed, key)
    split = cache.where_split_of(lines, key)
    without_names = ", ".join(SHOWN_NAMES[name] for name in coverage.sources_without)
    st.markdown(split_line(split, with_bars=not bars.counts.empty))
    count_tiles(events_page, events_params, where_parts(split))

    with chart_card(count_title(split.located, "located"), level=3):
        if located.empty:
            st.info(
                gettext(
                    "None of the selected events has coordinates. Sources with no "
                    "coordinates: %(names)s.",
                    names=without_names,
                )
            )
        else:
            base = basemap(theme.dark, session_language())
            st.plotly_chart(
                cache.points_map(
                    located,
                    shown.in_domain,
                    theme,
                    static_file_url(base.style_file),
                    base.number_font,
                    session_language(),
                ),
                config=chart_config(),
            )
            map_credit(base.credit)
            st.caption(approximate_help())
            chart_blocks(
                map_notes(
                    [SHOWN_NAMES[name] for name in coverage.sources_with],
                    [SHOWN_NAMES[name] for name in coverage.sources_without],
                )
            )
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
                )
            st.markdown(
                country_only_caption(split.countries_only, bars, countries, shown_bars)
            )
    if shown_bars is not None:
        draw_bars_table(country_bars(bars.counts, shown_bars), list(theme.colors))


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


def draw_bars_table(bars: pd.DataFrame, domains: list[str]) -> None:
    """Draw the table of the counts under the card of the bars.

    Args:
        bars: The result of `country_bars`.
        domains: The domains in the order of the legend.
    """
    table = bars_table(bars, domains)
    country, *numbers = table.columns
    st.dataframe(
        table,
        hide_index=True,
        placeholder="",
        column_config={
            country: st.column_config.TextColumn(pinned=True),
            **{
                name: st.column_config.NumberColumn(format=formats.count_format())
                for name in numbers
            },
        },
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
        incident_table(several[chosen].incidents, shown.link_sources)


def render_countries(
    by_country: pd.DataFrame,
    theme: Theme,
    countries_page: st.Page,
    countries_params: dict[str, list[str]],
) -> None:
    """Draw the countries section: the map, its note and the link to the ranking.

    Args:
        by_country: The incidents of each country.
        theme: The theme of the charts.
        countries_page: The Countries affected page, which the link under the note opens.
        countries_params: The query parameters of that link.
    """
    url = static_file_url(charts.COUNTRY_MAP["file"])
    with chart_card(gettext("Incidents per country"), level=2):
        st.plotly_chart(
            cache.countries_map(by_country, theme, url, session_language()),
            config=chart_config(),
        )
        st.markdown(
            gettext(
                "Incidents per country, states of the European list only. An "
                "incident counts once in each country that one of its sources "
                "gives it."
            )
        )
        draw_link(rank_countries_link(countries_page, countries_params))
