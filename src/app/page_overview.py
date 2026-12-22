"""The Overview page: the headline figures, the place tiles, the latest events, the timeline, the domains, the countries affected and the states named."""

from collections.abc import Callable

import streamlit as st

from app import (
    cache,
    language,
    overview,
    page_actors,
    page_countries,
    page_events,
    page_map,
)
from app.blocks import (
    domain_mix_card,
    link_params,
    page_lines,
    shown_or_message,
    stop_texts,
)
from app.state import view_state
from tracker.display import charts
from tracker.display.hub import REPO_ID, UNREACHABLE
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.texts import footer_text

URL_PATH = "overview"
TITLE = lazy_gettext("Overview")
DESCRIPTION = lazy_gettext(
    "The headline figures, the place tiles, the latest events, the timeline and the "
    "incidents per domain, with the countries affected and the states named."
)


def render(
    loaded: cache.Loaded,
    page_of: Callable[[str], st.Page],
) -> None:
    """Draw the title, the sections and the footer for the filters of the view.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the links to the other pages.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    theme = charts.theme_of(st.context.theme.type == "dark")

    st.title(gettext("Europe Hybrid Incidents Tracker"))
    page_lines(loaded, with_date=False)
    st.markdown(
        gettext(
            "Maps and charts of drone incidents, sabotage, cyber incidents and "
            "other events in Europe since 2022, as open and NonCommercial datasets "
            "record them. A reported incident is not a confirmed one, "
            "and a confirmed one is not an attribution. An attribution is a "
            "statement of the source named in each event, not an established fact: "
            "use the filters."
        )
    )

    key = cache.state_key(loaded, view.filters)
    tables = cache.tables_at(loaded, key)
    shown = shown_or_message(tables)
    if shown is None:
        return

    params = link_params(view.query, view.language, language.PARAM in st.query_params)
    overview.headline_figures(
        shown,
        view.filters,
        loaded.quality,
        len(loaded.published),
        page_of(page_events.URL_PATH),
        page_of(page_countries.URL_PATH),
        params,
    )
    overview.where_tiles(
        shown,
        key,
        page_of(page_map.URL_PATH),
        page_of(page_events.URL_PATH),
        params,
    )
    overview.latest_events(
        shown,
        page_of(page_events.URL_PATH),
        params,
    )
    overview.timeline(
        shown,
        tables.stops,
        view.filters,
        theme,
        stop_texts(tables.stops),
        loaded.revision_date,
        level=2,
    )
    domain_mix_card(gettext("Incidents per domain"), shown.in_domain, theme, level=2)
    overview.named_blocks(
        shown,
        key,
        view.filters,
        theme,
        page_of(page_countries.URL_PATH),
        page_of(page_actors.URL_PATH),
        params,
    )

    footer, failed = footer_text(
        repo_id=REPO_ID,
        revision=loaded.revision,
        revision_date=loaded.revision_date,
        configured=loaded.configured,
        hub_failure=loaded.hub_failure,
        unreachable=UNREACHABLE,
        from_snapshot=loaded.from_snapshot,
    )
    if failed:
        st.markdown(footer)
    else:
        st.caption(footer)
