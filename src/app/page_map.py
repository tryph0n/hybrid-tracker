"""The Geography page: the points map and the countries."""

from collections.abc import Callable

import streamlit as st

from app import cache, page_countries, page_incidents, where
from app.blocks import page_lines, session_theme, shown_or_message, view_params
from app.state import page_view
from tracker.display import gnss_view
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.pages import MAP_PATH

URL_PATH = MAP_PATH
TITLE = lazy_gettext("Geography")
DESCRIPTION = lazy_gettext(
    "Where the incidents happened: the points map and the incidents in each country."
)


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title and the sections of the map.

    The page stops with a message when the filters leave no incident.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the links to the Incidents and Countries affected pages.
    """
    view, filters = page_view()
    theme = session_theme()

    st.title(gettext("Geography"))
    page_lines(loaded)
    key = cache.state_key(loaded, filters)
    shown = shown_or_message(cache.tables_at(loaded, key))
    if shown is None:
        return

    params = view_params(view)
    where.render_where(
        shown,
        key,
        theme,
        view.countries,
        page_of(page_incidents.URL_PATH),
        params,
        gnss_view.layer_period(loaded.layer, filters.days),
    )
    where.render_countries(shown, theme, page_of(page_countries.URL_PATH), params)
