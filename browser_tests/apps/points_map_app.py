"""The points map of the app, with invented incidents, two filters, the GNSS layer and two languages.

The folder of this app has no `static` folder, so a page that nobody helps cannot draw
the map: `test_checks.py` reads it so. `test_points_map.py` answers the files.
"""

from unittest import mock

import pandas as pd
import streamlit as st
from plain_map import HOST, basemap_name, incidents, named_style

from app import points_map, print_charts
from app.blocks import session_theme, static_file_url
from tracker import gnss_cells
from tracker.display import charts

HTML_TITLE = "<img src=x onerror=\"document.title='ran'\">"
INCIDENTS = [
    (HTML_TITLE, "Air", 0.0, 50.0),
    ("A drone over a port", "Air", 12.0, 50.0),
    ("A drone over the port again", "Air", 12.0, 50.0),
    ("A third drone over the port", "Air", 12.0, 50.0),
    ("A cable cut", "Sabotage", 0.0, 42.0),
    ("A spy", "Espionage", 12.0, 42.0),
    ("A ship near a cable", "Maritime", 6.0, 42.0),
    ("A false report", "Information", 6.0, 50.0),
]
DOMAINS = {
    "Air and sabotage": {"Air", "Sabotage"},
    "Air": {"Air"},
    "Espionage": {"Espionage"},
    "No incident": set(),
    "Five domains": {"Air", "Sabotage", "Espionage", "Maritime", "Information"},
}


# The part of the French config that the tests read, with no compiled catalogue. Not a
# docstring: Streamlit writes a text that stands alone in a script on the page.
FRENCH = {
    "locale": "fr",
    "locales": {"fr": {"dictionary": {"Reset view": "Vue de départ"}}},
}

# The French texts of the component that the tests read.
FRENCH_TEXTS = {
    "Full screen": "Plein écran",
    "Close full screen": "Fermer le plein écran",
}


def cells(basemap: str) -> charts.GnssLayer:
    """A layer with one cell that has data."""
    table = gnss_cells.read_table()
    rows = pd.DataFrame(
        {
            "cell_id": [0],
            "low_quality_count": 1,
            "total_aircraft_count": 100,
            "days_with_data": 30,
        }
    )
    files = [f"{HOST}/{table[key]}" for key in ("file", "coarse_file")]
    return charts.GnssLayer(rows, *files, named_style(basemap))


def url_of_a_new_release(name: str) -> str:
    """The URL of the same file, which the browser takes for another one."""
    return static_file_url(name) + "#new"


st.title("The points map alone")
print_charts.render()
shown = DOMAINS[st.radio("Filter", list(DOMAINS), horizontal=True)]
language = st.radio("Language", ["en", "fr"])
dark = session_theme().dark
basemap = basemap_name(dark, language)
picked = st.pills(
    "Countries",
    ["CY", "MT", "PT", "UA"],
    selection_mode="multi",
    default=st.query_params.get_all("countries"),
)
if language == "fr":
    picked = picked[::-1]  # as the French names have another order
url_of = url_of_a_new_release if st.toggle("New release") else static_file_url
layer = cells(basemap) if st.toggle("Cells") else None
located, in_domain = incidents([row for row in INCIDENTS if row[1] in shown])
if located.empty:
    st.info("No incident at a place")
else:
    figure = charts.points_map(
        located,
        in_domain,
        charts.theme_of(dark, "#ffffff", "#000000", "#888888"),
        f"{HOST}/{basemap}.json",
        "Font",
        layer,
    )
    config = charts.chart_config() | (FRENCH if language == "fr" else {})
    texts = FRENCH_TEXTS if language == "fr" else {}
    with (
        mock.patch.object(points_map, "static_file_url", url_of),
        mock.patch.object(points_map, "gettext", lambda text: texts.get(text, text)),
    ):
        points_map.draw_points_map(
            figure, config=config, alt="Map of the incidents", countries=picked
        )
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
