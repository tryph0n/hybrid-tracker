"""The blocks that the chart sections share."""

import streamlit as st

from tracker.display.i18n import gettext
from tracker.display.texts import ChartNotes

CHART_CONFIG = {"scrollZoom": False}
"""The Plotly config of each chart of the page."""


def chart_note(text: str) -> None:
    """Show the note of a chart as body text in a bordered block."""
    with st.container(border=True):
        st.markdown(text)


def share_link(query: str) -> None:
    """Show the address of the current view, which the visitor copies.

    Args:
        query: The query string of the filters that are not at their default.
    """
    base = st.context.url or ""
    st.caption(gettext("Link to this view"))
    st.code(f"{base}?{query}" if query else base, language=None, wrap_lines=True)


def chart_blocks(notes: ChartNotes) -> None:
    """Show the details of a chart, one block each, closed when the page loads."""
    for label, paragraphs in notes.blocks:
        with st.expander(label):
            for paragraph in paragraphs:
                st.markdown(paragraph)
