"""The Overview page: the dashboard as it was before the navigation."""

import streamlit as st

from app import cache, overview
from app.blocks import shown_or_stop, stop_texts
from app.state import view_state
from tracker.display import charts
from tracker.display.hub import REPO_ID, UNREACHABLE
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.texts import footer_text

URL_PATH = "overview"
TITLE = lazy_gettext("Overview")


def render(loaded: cache.Loaded) -> None:
    """Draw the title, the sections and the footer for the filters of the view.

    Args:
        loaded: The published data, from `cache.load`.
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
    shown = shown_or_stop(tables)

    overview.render(shown, tables.stops, view.filters, theme, stop_texts(tables.stops))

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
