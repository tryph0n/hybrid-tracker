"""The points map of the app, with invented incidents, a filter and the GNSS layer.

The folder of this app has no `static` folder, so a page that nobody helps cannot draw
the map: `test_checks.py` reads it so. `test_points_map.py` answers the files.
"""

import pandas as pd
import streamlit as st
from plain_map import HOST, incidents, land_style

from app.points_map import draw_points_map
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
]
DOMAINS = {
    "Air and sabotage": {"Air", "Sabotage"},
    "Air": {"Air"},
    "Espionage": {"Espionage"},
    "No incident": set(),
}


def cells() -> charts.GnssLayer:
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
    return charts.GnssLayer(rows, *files, land_style(dark=False))


st.title("The points map alone")
shown = DOMAINS[st.radio("Filter", list(DOMAINS))]
layer = cells() if st.toggle("Cells") else None
located, in_domain = incidents([row for row in INCIDENTS if row[1] in shown])
if located.empty:
    st.info("No incident at a place")
else:
    figure = charts.points_map(
        located,
        in_domain,
        charts.theme_of(False, "#ffffff", "#000000", "#888888"),
        f"{HOST}/land.json",
        "Font",
        layer,
    )
    draw_points_map(figure, config=charts.chart_config(), alt="Map of the incidents")
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
