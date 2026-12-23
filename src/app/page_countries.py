"""The Countries affected page: a ranking of the 43 states, then the figures of one country."""

from collections.abc import Callable
from dataclasses import replace

import pandas as pd
import streamlit as st

from app import cache, option_labels, overview, sidebar
from app.blocks import (
    EVENTS_PATH,
    LIST_ALL_LABEL,
    Tile,
    TileLink,
    chart_note,
    domain_mix_card,
    draw_link,
    filter_link,
    page_lines,
    stop_texts,
    tile_row,
)
from app.page_controls import COUNTRIES_PATH, COUNTRY_CHOSEN_KEY, COUNTRY_KEY
from app.state import view_state
from tracker.display import charts, formats
from tracker.display.countries import (
    MIN_POPULATION,
    RATE_FORMAT,
    country_ranking,
)
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import country_name, country_sort_key
from tracker.display.texts import last_30_note, tile_helps
from tracker.display.views import Filters, Shown, SourceStop
from tracker.reference.population import Population, load_population
from tracker.schema import EUROPEAN_STATES
from tracker.sources import APP_DATASETS

URL_PATH = COUNTRIES_PATH
TITLE = lazy_gettext("Countries affected")
DESCRIPTION = lazy_gettext(
    "A ranking of the 43 states of the European list with the incidents per "
    "million people, and the incidents of one country."
)
PARAM = COUNTRY_KEY
"""The key of the selector, also its name in the address."""

LATEST = 10
"""The number of incidents in the table of the latest incidents of the country."""

CHOSEN = COUNTRY_CHOSEN_KEY
"""The session key of the chosen country: no widget owns it, so it outlasts a page switch."""


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the ranking of the states, then the country selector and its panels.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the link to the Events page.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    theme = charts.theme_of(st.context.theme.type == "dark")
    population = load_population()

    st.title(gettext("Countries affected"))
    page_lines(loaded)
    st.caption(
        gettext(
            "An incident counts in each country that a source gives it: the country "
            "where the source places the incident, or the country of its target."
        )
    )
    ranked = cache.tables_of(loaded, replace(view.filters, countries=()))
    counts = (
        ranked.shown.by_country
        if ranked.shown is not None
        else pd.DataFrame({"code": [], "events": []})
    )
    by_domain = (
        ranked.shown.by_country_domain
        if ranked.shown is not None
        else pd.DataFrame({"code": [], "domain": [], "events": []})
    )
    ranking = country_ranking(counts, population.values, by_domain)
    in_filter = ranking[ranking["code"].isin(view.filters.countries)]
    start = in_filter if len(in_filter) else ranking
    ranking_table(ranking, population, theme)
    st.header(gettext("One country"))
    code = choose_country(ranking, str(start.iloc[0]["code"]))
    st.caption(
        gettext(
            "The figures, the timeline, the domains and the latest incidents "
            "below are for %(country)s only: this page replaces the Countries "
            "filter of the sidebar with this country. The other filters apply.",
            country=country_name(code),
        )
    )
    tables = cache.tables_of(loaded, replace(view.filters, countries=(code,)))
    if tables.shown is None:
        st.info(gettext("No incident of this country matches these filters."))
        if tables.stops:
            chart_note("\n\n".join(stop_texts(tables.stops)))
    else:
        country_panels(
            tables.shown,
            replace(view.filters, countries=(code,)),
            tables.stops,
            theme,
            loaded.revision_date,
            code,
            page_of(EVENTS_PATH),
        )


def remember_choice() -> None:
    """Keep the country that the user picked in the selector under `CHOSEN`."""
    st.session_state[CHOSEN] = st.session_state[PARAM]


def choose_country(ranking: pd.DataFrame, default: str) -> str:
    """Draw the selector, keep the chosen code in the address and return it.

    The address parameter `country` sets the selector once for each session. A
    value that is not one of the 43 states (also a lower-case code or an empty
    value) gives the default. The code is written back on each run, because a
    change of page clears a parameter that no widget is bound to.

    The options are the codes of the ranking in the order of the count, whatever
    sort the reader gives the ranking table with a click on a header. Each label
    ends with the incidents of the state.

    Args:
        ranking: The ranking, from `country_ranking`.
        default: The start value when the address names no valid country and the
            session has no earlier choice: the country with the most incidents
            among the Countries filter of the sidebar (all states when it is empty).
            A default is not a choice: only a pick in the selector or a valid
            `country` in the address is kept under `CHOSEN`, so that choice
            stays after a visit to another page.

    Returns:
        The code of the chosen country.
    """
    options = [str(code) for code in ranking["code"]]
    events = dict(zip(ranking["code"], ranking["events"], strict=True))
    first_draw = PARAM not in st.session_state
    sidebar.start_from_link(PARAM, options, st.session_state.get(CHOSEN, default))
    code = option_labels.selectbox(
        gettext("Country"),
        options,
        format_func=lambda code: f"{country_name(code)} ({events[code]})",
        help=gettext(
            "The states are in the order of their incidents: most incidents "
            "first, then by name. The number in brackets is the incidents of "
            "the state with the filters of the sidebar, except the Countries "
            "filter."
        ),
        key=PARAM,
        required=True,
        on_change=remember_choice,
    )
    if first_draw and st.query_params.get(PARAM) in options:
        st.session_state[CHOSEN] = code
    if st.query_params.get(PARAM) != code:
        st.query_params[PARAM] = code
    return code


def country_panels(
    shown: Shown,
    filters: Filters,
    stops: list[SourceStop],
    theme: charts.Theme,
    data_date: str,
    code: str,
    events_page: st.Page,
) -> None:
    """Draw the tiles, the timeline, the domain mix and the latest incidents of one country.

    Args:
        shown: The tables of the filters with the Countries filter on this country.
        filters: Those filters.
        stops: The sources that stop before the end of the period.
        theme: The theme of the charts.
        data_date: The date of the data, `Loaded.revision_date`.
        code: The country, a two-letter code, for the link to its incidents.
        events_page: The Events page.
    """
    tiles(shown, events_page, code)
    overview.timeline(
        shown, stops, filters, theme, stop_texts(stops), data_date, level=3
    )
    domain_mix_card(gettext("Domains"), shown.in_domain, theme, level=3)
    st.subheader(gettext("Latest incidents"))
    st.dataframe(
        shown.lines.head(LATEST)[["date", "title", "domain_label"]],
        hide_index=True,
        placeholder="",
        column_config={
            "date": st.column_config.DateColumn(gettext("Date"), format="YYYY-MM-DD"),
            "title": st.column_config.TextColumn(gettext("What"), width="large"),
            "domain_label": gettext("Domain"),
        },
    )
    st.caption(
        gettext(
            "Up to %(count)d incidents of this country, the newest first.",
            count=LATEST,
        )
    )
    draw_link(incidents_link(events_page, code))


def incidents_link(events_page: st.Page, code: str) -> TileLink:
    """Return the link that lists all the incidents of one country.

    The tile Incidents and the link under "Latest incidents" both use it, because
    they open the same list.

    Args:
        events_page: The Events page.
        code: The country, a two-letter code.
    """
    return filter_link(str(LIST_ALL_LABEL), events_page, {"countries": [code]})


def tiles(shown: Shown, events_page: st.Page, code: str) -> None:
    """Draw the tiles of the Overview that apply to one country.

    Each tile has a link that lists its incidents on the Events page with the
    Countries filter on this country. A tile of 0 has no link.

    Args:
        shown: The tables of the filters with the Countries filter on this country.
        events_page: The Events page.
        code: The country, a two-letter code.
    """
    incidents = len(shown.lines)
    helps = tile_helps(
        "",
        shown.delayed_names,
        {country_name(code): n for code, n in shown.official.items()},
        shown.official_count,
        incidents,
    )
    tile_row(
        [
            Tile(
                gettext("Incidents"),
                formats.number(incidents),
                help=gettext("The incidents of this country that pass the filters."),
                link=incidents_link(events_page, code),
            ),
            overview.last_30_tile(
                shown,
                helps["Last 30 days"],
                overview.last_30_link(shown, events_page, countries=[code]),
            ),
            Tile(
                str(overview.TILE_LABELS["Officially attributed"]),
                formats.share(shown.official_count / incidents),
                help=helps["Officially attributed"],
                link=overview.official_link(shown, events_page, countries=[code]),
            ),
        ]
    )
    if shown.last_30_month_dated:
        st.caption(last_30_note())


def ranking_table(
    ranking: pd.DataFrame, population: Population, theme: charts.Theme
) -> None:
    """Draw the ranking of the states, its notes and the credit of the population.

    A click on a header sorts the rows in the browser: the rank stays that of the count.

    Args:
        ranking: The ranking in the order of the count, from `country_ranking`.
        population: The population table, for the credit line.
        theme: The theme of the charts: the bars of the table take its text colour.
    """
    st.header(gettext("Ranking of the states"))
    st.caption(
        gettext(
            "All 43 states of the European list, with the filters of the "
            "sidebar except the Countries filter. The rank follows the number "
            "of incidents, and states with the same number share a rank. A "
            "click on a header sorts the rows, and the ranks stay."
        )
    )
    bar_help = gettext("The bar runs from 0 to the highest value of this column.")
    top_rate = ranking["rate"].max()
    st.dataframe(
        ranking[["rank", "country", "events", "main_domain", "population", "rate"]],
        hide_index=True,
        placeholder="",
        column_config={
            "rank": st.column_config.NumberColumn(
                gettext("Rank"), format="%d", pinned=True
            ),
            "country": st.column_config.TextColumn(gettext("Country"), pinned=True),
            "events": st.column_config.ProgressColumn(
                gettext("Incidents"),
                help=bar_help,
                format=formats.count_format(),
                min_value=0,
                max_value=max(int(ranking["events"].max()), 1),
                color=theme.ink,
            ),
            "main_domain": st.column_config.TextColumn(
                gettext("Main domain"),
                help=gettext(
                    "The domain with the most incidents of the state, with its "
                    "number in brackets. Domains that share the highest number "
                    "are all named. An incident in two domains counts in both."
                ),
            ),
            "population": st.column_config.NumberColumn(
                gettext("Population"), format=formats.count_format()
            ),
            "rate": st.column_config.ProgressColumn(
                gettext("Incidents per million"),
                help=bar_help,
                format=RATE_FORMAT,
                min_value=0,
                max_value=float(top_rate) if top_rate > 0 else 1.0,
                color=theme.ink,
            ),
        },
    )
    st.caption(
        gettext(
            "A state of fewer than %(minimum)s people shows no rate: one "
            "incident there would give a rate that reads as high.",
            minimum=formats.number(MIN_POPULATION),
        )
    )
    st.caption(
        gettext(
            "No rate is shown for %(countries)s: the World Bank gives no "
            "population figure.",
            countries=", ".join(
                country_name(code)
                for code in sorted(
                    EUROPEAN_STATES - population.values.keys(), key=country_sort_key
                )
            ),
        )
    )
    source = APP_DATASETS["population"]
    st.caption(
        gettext(
            "Population: %(source)s, reference year %(year)d. The rate is the "
            "incidents of the selection for each million people of that year.",
            source=f"[{source.title}]({source.homepage})",
            year=population.year,
        )
    )
