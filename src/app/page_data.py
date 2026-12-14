"""The Data and method page: the Sources table and the notes that read it."""

from collections.abc import Callable
from datetime import date

import pandas as pd
import streamlit as st

from app import cache, page_credits
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.views import sources_table
from tracker.sources import SOURCES
from tracker.sources.base import ContextSource

URL_PATH = "data"
TITLE = lazy_gettext("Data and method")


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the scope sentence and the Sources section.

    Every figure of the page is about the whole published data and ignores the
    filters of the sidebar.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the link to Credits.
    """
    st.title(gettext("Data and method"))
    st.caption(
        gettext(
            "Every figure on this page is about the whole published data and "
            "ignores the filters."
        )
    )
    sources_section(
        loaded.events,
        loaded.quality,
        loaded.listed_sources,
        loaded.context,
        page_of(page_credits.URL_PATH),
    )


def sources_section(
    all_events: pd.DataFrame,
    quality: pd.DataFrame | None,
    listed_sources: list[str],
    context: dict[str, tuple[date, date] | None],
    credits_page: st.Page,
) -> None:
    """Draw the Sources section: the table, the context notes and the Credits link.

    Args:
        all_events: The published events, before the filters.
        quality: The quality table of the download, or None.
        listed_sources: The sources of the table, context sources included.
        context: The first and the newest day of each context source.
        credits_page: The Credits page, which holds the citation of each source.
    """
    st.subheader(gettext("Sources"))
    st.dataframe(
        sources_table(all_events, quality, listed_sources, context, SOURCES),
        # A missing value shows as a blank cell, not "None", and Events stays a
        # number column, so it sorts as numbers.
        placeholder="",
        hide_index=True,
        column_config={
            "Short name": gettext("Short name"),
            "Source": gettext("Source"),
            "Update": gettext("Update"),
            "Events": st.column_config.NumberColumn(
                gettext("Events"),
                help=gettext(
                    "The rows of the source in the published data, whatever the "
                    "filters. One incident can have rows from several sources, so "
                    "the Events page, which counts incidents, shows other numbers. "
                    "Blank: the source holds no incidents (see the note below)."
                ),
            ),
            "Downloaded": st.column_config.TextColumn(
                gettext("Downloaded"),
                help=gettext("Time of the download whose data this table shows."),
            ),
            "Updated by source": st.column_config.TextColumn(
                gettext("Updated by source"),
                help=gettext(
                    "Date of the last change that the source gives. "
                    "Blank: the source gives no date. The To column gives the "
                    "newest day of its data."
                ),
            ),
            "From": gettext("From"),
            "To": gettext("To"),
            "Licence": gettext("Licence"),
            "Link": st.column_config.LinkColumn(gettext("Link")),
        },
    )
    context_notes = [
        gettext(
            "%(name)s holds %(holds)s, no incidents: its Events cell is blank.",
            name=SOURCES[name].short_name,
            holds=gettext(adapter.holds),
        )
        for name in listed_sources
        if isinstance(adapter := SOURCES[name].adapter, ContextSource)
    ]
    if context_notes:
        st.caption(" ".join(context_notes))
    st.page_link(credits_page, label=gettext("Credits"))
