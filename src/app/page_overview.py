"""The Overview page: the dashboard as it was before the navigation."""

from collections.abc import Callable

import streamlit as st

from app import cache, events, overview, page_credits, sources, where
from app.blocks import chart_note
from app.state import view_state
from tracker.display import charts
from tracker.display.hub import REPO_ID, UNREACHABLE
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.texts import footer_text, stop_text
from tracker.sources import SOURCES

URL_PATH = "overview"
TITLE = lazy_gettext("Overview")


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the sections and the footer for the filters of the view.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the links to other pages.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    theme = charts.theme_of(st.context.theme.type == "dark")

    st.title(gettext("Europe Hybrid Incidents Tracker"))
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

    tables = cache.tables_of(loaded, view.filters)
    stop_texts = [
        stop_text(stop, cache.SHOWN_NAMES[stop.source], SOURCES[stop.source].gap_reason)
        for stop in tables.stops
    ]
    if tables.shown is None:
        st.info(gettext("No event matches these filters."))
        if stop_texts:
            chart_note("\n\n".join(stop_texts))
        st.stop()

    overview.render(tables.shown, tables.stops, view.filters, theme, stop_texts)
    where.render_where(tables.shown, theme, view.countries)
    where.render_countries(tables.shown.by_country, theme)

    events.render(tables.shown)
    sources.render(
        loaded.events,
        loaded.quality,
        loaded.listed_sources,
        loaded.context,
        page_of(page_credits.URL_PATH),
    )
    footer, failed = footer_text(
        repo_id=REPO_ID,
        revision=loaded.revision,
        revision_date=loaded.revision_date,
        configured=loaded.configured,
        hub_failure=loaded.hub_failure,
        unreachable=UNREACHABLE,
    )
    if failed:
        st.markdown(footer)
    else:
        st.caption(footer)
