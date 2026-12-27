"""The Overview page: the headline figures, the place tiles, the latest incidents, the timeline, the domains, the countries affected and the states named."""

from collections.abc import Callable

import streamlit as st

from app import (
    cache,
    overview,
    page_actors,
    page_countries,
    page_incidents,
    page_map,
)
from app.blocks import (
    domain_mix_card,
    page_lines,
    session_theme,
    shown_or_message,
    view_params,
)
from app.state import page_view
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.pages import OVERVIEW_PATH, PROJECT_SENTENCE, WARNING
from tracker.display.texts import SITE_NAME

URL_PATH = OVERVIEW_PATH
TITLE = lazy_gettext("Overview")
DESCRIPTION = lazy_gettext(
    "The headline figures, the place tiles, the latest incidents, the timeline and the "
    "incidents per domain, with the countries affected and the states named."
)


def render(
    loaded: cache.Loaded,
    page_of: Callable[[str], st.Page],
) -> None:
    """Draw the title and the sections for the filters of the view.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the links to the other pages.
    """
    view, filters = page_view()
    theme = session_theme()

    st.title(SITE_NAME)
    page_lines(loaded, with_date=False)
    st.markdown(f"{PROJECT_SENTENCE} {WARNING} {gettext('Use the filters.')}")

    key = cache.state_key(loaded, filters)
    tables = cache.tables_at(loaded, key)
    shown = shown_or_message(tables)
    if shown is None:
        return

    params = view_params(view)
    overview.headline_figures(
        shown,
        filters,
        loaded.quality,
        len(loaded.published),
        page_of(page_incidents.URL_PATH),
        page_of(page_countries.URL_PATH),
        params,
    )
    overview.where_tiles(
        shown,
        key,
        page_of(page_map.URL_PATH),
        page_of(page_incidents.URL_PATH),
        params,
    )
    overview.latest_incidents(
        shown,
        page_of(page_incidents.URL_PATH),
        params,
    )
    overview.timeline(
        shown,
        tables.stops,
        filters,
        theme,
        loaded.revision_date,
        level=2,
    )
    domain_mix_card(
        gettext("Incidents per domain"),
        shown.in_domain,
        theme,
        level=2,
        note=tables.domain_note,
    )
    overview.named_blocks(
        shown,
        key,
        filters,
        theme,
        page_of(page_countries.URL_PATH),
        page_of(page_actors.URL_PATH),
        params,
    )
