"""The Sources section of the page."""

from datetime import date

import pandas as pd
import streamlit as st

from tracker.display.views import sources_table
from tracker.sources import SOURCES
from tracker.sources.base import ContextSource


def render(
    all_events: pd.DataFrame,
    quality: pd.DataFrame | None,
    listed_sources: list[str],
    context: dict[str, tuple[date, date] | None],
) -> None:
    """Draw the Sources section: the table, the context notes and the citations.

    Args:
        all_events: The published events, before the filters.
        quality: The quality table of the download, or None.
        listed_sources: The sources of the table, context sources included.
        context: The first and the newest day of each context source.
    """
    st.divider()
    st.subheader("Sources")
    st.dataframe(
        sources_table(all_events, quality, listed_sources, context, SOURCES),
        # A missing value shows as a blank cell, not "None", and Events stays a
        # number column, so it sorts as numbers.
        placeholder="",
        hide_index=True,
        column_config={
            "Events": st.column_config.NumberColumn(
                "Events",
                help="Blank: the source holds no incidents (see the note below).",
            ),
            "Downloaded": st.column_config.TextColumn(
                "Downloaded",
                help="Time of the download whose data this table shows.",
            ),
            "Updated by source": st.column_config.TextColumn(
                "Updated by source",
                help=(
                    "Date of the last change that the source gives. "
                    "Blank: the source gives no date. The To column gives the "
                    "newest day of its data."
                ),
            ),
            "Link": st.column_config.LinkColumn("Link"),
        },
    )
    context_notes = [
        f"{SOURCES[name].short_name} holds {adapter.holds}, no incidents: its "
        "Events cell is blank."
        for name in listed_sources
        if isinstance(adapter := SOURCES[name].adapter, ContextSource)
    ]
    if context_notes:
        st.caption(" ".join(context_notes))
    st.caption(
        " ".join(
            f"{SOURCES[name].citation} {SOURCES[name].licence}."
            for name in listed_sources
        )
    )
