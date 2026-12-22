"""The Geography page: the points map and the countries, with a period slider."""

from collections.abc import Callable

import streamlit as st

from app import cache, language, page_countries, page_events, sidebar, where
from app.blocks import link_params, page_lines, shown_or_message
from app.state import view_state
from tracker.display import charts
from tracker.display.i18n import gettext, lazy_gettext

URL_PATH = "map"
TITLE = lazy_gettext("Geography")
DESCRIPTION = lazy_gettext(
    "Where the events happened: the points map and the incidents in each country."
)


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the period slider and the sections of the map.

    The page stops with a message when the filters leave no event, after the
    slider, so a visitor on a phone can widen the period.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the links to the Events and Countries affected pages.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    theme = charts.theme_of(st.context.theme.type == "dark")

    st.title(gettext("Geography"))
    page_lines(loaded)
    sidebar.period_slider()
    if view.month_note:
        st.caption(view.month_note)
    key = cache.state_key(loaded, view.filters)
    shown = shown_or_message(cache.tables_at(loaded, key))
    if shown is None:
        return

    params = link_params(view.query, view.language, language.PARAM in st.query_params)
    where.render_where(
        shown,
        key,
        theme,
        view.countries,
        page_of(page_events.URL_PATH),
        params,
    )
    where.render_countries(
        shown.by_country, theme, page_of(page_countries.URL_PATH), params
    )
