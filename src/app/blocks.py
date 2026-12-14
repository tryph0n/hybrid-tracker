"""The blocks that the chart sections share."""

import streamlit as st

from tracker.display.i18n import gettext
from tracker.display.texts import ChartNotes

CHART_CONFIG = {"scrollZoom": False}
"""The Plotly config of each chart of the page."""

OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"
"""The copyright page of OpenStreetMap, the same link in every language."""

OPENFREEMAP_URL = "https://openfreemap.org"
"""The site of the provider of the dark basemap."""

OPENMAPTILES_URL = "https://openmaptiles.org/"
"""The site of the schema and design of the dark basemap, as its licence asks."""


def map_credit(dark: bool) -> None:
    """Show the credit of the tiles of the map right under it.

    The credit control of the map folds after a pan, so this caption stays in view.
    The dark basemap is an OpenMapTiles style served by OpenFreeMap, so its caption
    names both with the OpenStreetMap credit.

    Args:
        dark: True when the map draws the dark basemap.
    """
    osm = f"[{gettext('© OpenStreetMap contributors')}]({OSM_COPYRIGHT_URL})"
    if dark:
        st.caption(
            f"[OpenFreeMap]({OPENFREEMAP_URL}) "
            f"[© OpenMapTiles]({OPENMAPTILES_URL}) {osm}"
        )
    else:
        st.caption(osm)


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
