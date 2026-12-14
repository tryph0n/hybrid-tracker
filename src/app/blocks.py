"""The blocks that the chart sections share."""

import streamlit as st

from tracker.display.i18n import gettext
from tracker.display.texts import ChartNotes

CHART_CONFIG = {"scrollZoom": False}
"""The Plotly config of each chart of the page."""

OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"
"""The copyright page of OpenStreetMap, the same link in every language."""


def map_credit() -> None:
    """Show the credit of the OpenStreetMap tiles right under a map.

    The credit control of the map folds after a pan, so this caption stays in view.
    """
    st.caption(f"[{gettext('© OpenStreetMap contributors')}]({OSM_COPYRIGHT_URL})")


def chart_note(text: str) -> None:
    """Show the note of a chart as body text in a bordered block."""
    with st.container(border=True):
        st.markdown(text)


def chart_blocks(notes: ChartNotes) -> None:
    """Show the details of a chart, one block each, closed when the page loads."""
    for label, paragraphs in notes.blocks:
        with st.expander(label):
            for paragraph in paragraphs:
                st.markdown(paragraph)
