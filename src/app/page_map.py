"""The Map page: the points map, the countries and the places-less list, with a period slider."""

from collections.abc import Callable

import streamlit as st

from app import cache, language, page_countries, page_events, sidebar, where
from app.blocks import link_params, shown_or_stop
from app.state import view_state
from tracker.display import charts
from tracker.display.i18n import gettext, lazy_gettext

URL_PATH = "map"
TITLE = lazy_gettext("Map")
DESCRIPTION = lazy_gettext(
    "Where the events happened: the points map, the incidents in each country and the incidents with no place."
)


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the period slider and the sections of the map.

    The page stops with a message when the filters leave no event, after the
    slider, so a visitor on a phone can widen the period.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the links to the Events and Countries pages.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    theme = charts.theme_of(st.context.theme.type == "dark")

    st.title(gettext("Map"))
    sidebar.period_slider()
    if view.month_note:
        st.caption(view.month_note)
    shown = shown_or_stop(cache.tables_of(loaded, view.filters))

    params = link_params(view.query, view.language, language.PARAM in st.query_params)
    where.render_where(
        shown,
        theme,
        view.countries,
        page_of(page_events.URL_PATH),
        {**params, page_events.WHERE_KEY: [page_events.WHERE_ALL]},
    )
    where.render_countries(
        shown.by_country, theme, page_of(page_countries.URL_PATH), params
    )
