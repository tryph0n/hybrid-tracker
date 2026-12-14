"""The Data and method page: the Sources table and the notes that read it."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from app import cache, page_credits
from app.blocks import CHART_CONFIG
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.views import coverage_bars, freshness_table, sources_table
from tracker.sources import SOURCES
from tracker.sources.base import ContextSource

URL_PATH = "data"
TITLE = lazy_gettext("Data and method")


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the scope sentence, the Sources section and the coverage.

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
    table = sources_table(
        loaded.events, loaded.quality, loaded.listed_sources, loaded.context, SOURCES
    )
    sources_section(table, loaded.listed_sources, page_of(page_credits.URL_PATH))
    coverage_section(table)
    freshness_section(loaded.quality, loaded.listed_sources)


def sources_section(
    table: pd.DataFrame, listed_sources: list[str], credits_page: st.Page
) -> None:
    """Draw the Sources section: the table, the context notes and the Credits link.

    Args:
        table: The Sources table from `sources_table`.
        listed_sources: The sources of the table, context sources included.
        credits_page: The Credits page, which holds the citation of each source.
    """
    st.subheader(gettext("Sources"))
    st.dataframe(
        table,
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


def coverage_section(table: pd.DataFrame) -> None:
    """Draw the coverage chart, its caption and the note on the sources with no dates.

    Args:
        table: The Sources table from `sources_table`.
    """
    st.subheader(gettext("Period covered by each source"))
    bars, undated = coverage_bars(table)
    if not bars.empty:
        st.plotly_chart(cache.coverage_chart(bars), config=CHART_CONFIG)
    st.caption(
        gettext(
            "Each bar runs from the first to the newest event day of a source. "
            "A rise in counts can follow a new source and not a real change."
        )
    )
    if undated:
        st.caption(
            gettext(
                "No bar for %(names)s: the source gives no dates that the page "
                "can read.",
                names=", ".join(undated),
            )
        )


def freshness_section(quality: pd.DataFrame | None, listed_sources: list[str]) -> None:
    """Draw the freshness table, or say that its figures are missing.

    Args:
        quality: The quality table of the download, or None.
        listed_sources: The sources of the Sources table.
    """
    st.subheader(gettext("Freshness of each source"))
    table = freshness_table(quality, listed_sources, SOURCES)
    if table is None:
        st.info(gettext("The freshness figures are missing: no quality table."))
        return
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "Short name": gettext("Short name"),
            "Rows": st.column_config.NumberColumn(gettext("Rows")),
            "Added": st.column_config.NumberColumn(gettext("Added")),
            "Removed": st.column_config.NumberColumn(gettext("Removed")),
            "Newest event": gettext("Newest event"),
            "Last fetch": gettext("Last fetch"),
        },
    )
    st.caption(
        gettext(
            "Figures of the newest run of the quality table. Added and Removed "
            "count the rows that this run added to and removed from the source."
        )
    )
