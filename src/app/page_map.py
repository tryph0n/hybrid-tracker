"""The Map page: the points map, the countries and the places-less list, with a period slider."""

from collections.abc import Callable
from urllib.parse import parse_qs

import streamlit as st

from app import cache, language, page_events, sidebar, where
from app.blocks import shown_or_stop
from app.state import view_state
from tracker.display import charts
from tracker.display.i18n import gettext, lazy_gettext

URL_PATH = "map"
TITLE = lazy_gettext("Map")


def events_link_params(
    query: str, language_code: str, in_address: bool
) -> dict[str, list[str]]:
    """Return the query parameters of the link to the Events page.

    A link opened in a new tab starts a session that takes the filters from the
    address only, so the link carries them. `lang` goes along only when the
    address of the view holds it, as for the other links of the app.

    Args:
        query: The query string of the filters, as `share_query` gives it.
        language_code: The language of the view.
        in_address: True when the address of the view holds `lang`.
    """
    params = parse_qs(query, keep_blank_values=True)
    if in_address:
        params[language.PARAM] = [language_code]
    return params


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the period slider and the sections of the map.

    The page stops with a message when the filters leave no event, after the
    slider, so a visitor on a phone can widen the period.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the link to the Events page.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    theme = charts.theme_of(st.context.theme.type == "dark")

    st.title(gettext("Map"))
    sidebar.period_slider()
    if view.month_note:
        st.caption(view.month_note)
    shown = shown_or_stop(cache.tables_of(loaded, view.filters))

    where.render_where(
        shown,
        theme,
        view.countries,
        page_of(page_events.URL_PATH),
        events_link_params(
            view.query, view.language, language.PARAM in st.query_params
        ),
    )
    where.render_countries(shown.by_country, theme)
