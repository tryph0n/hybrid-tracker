"""The points map, drawn by a component that keeps it in the page.

`st.plotly_chart` makes a new map at each change of a filter, so the reader loses the
zoom, the place and the hidden legend entries. This component updates the map in place.
It is the one exception of record 0005 ("Custom CSS"): the page calls `draw_points_map`,
and only this module knows how the map gets to the browser, so `st.plotly_chart` can
take its place when Streamlit keeps the map by itself.

This module decides all that the map shows: the traces, the look in each theme, the
buttons and the texts. The script (`points_map.js`) only draws them, in the look of the
theme that the page has. It gets one object:

- `figure`: the figure as a JSON text, with no template. A text is parsed again for each
  draw, so plotly.js never changes the data that Streamlit keeps.
- `looks`: the template of the figure in each theme, by the CSS `color-scheme` of the
  page. Python does not run when a reader only changes the theme.
- `theme`: the theme of the run, for a page whose `color-scheme` names neither.
- `config`: the config of plotly.js, equal at each call in one language, because
  plotly.js builds the map again when it changes.
- `plotly`: the URL of the plotly.js file, and its version, by which the script knows
  its library from the one of another chart.
- `alt`: the accessible name.
- `full_screen`: the two names of the button that opens the map on the whole window
  (`open`) and closes it (`close`).
- `countries`: the codes of the picked countries (`codes`) and the box that holds them
  (`box`), or no box. The map goes there when the codes change, and else it keeps the
  view of the reader. The script computes the zoom, because only the browser knows the
  size of the map.
- `loading`: the text that the script shows over the map when a draw is slow.
- `failure`: the text that the script shows when it cannot draw the map.
"""

from collections.abc import Collection
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from app.blocks import session_theme, static_file_url
from tracker.display.charts import CHART_BUTTONS_REMOVED, countries_box
from tracker.display.design import chart_template
from tracker.display.i18n import gettext
from tracker.display.plotly_file import PLOTLY_JS_VERSION, ensure_plotly_js

COMPONENT = st.components.v2.component(
    "points_map",
    js=Path(__file__).with_suffix(".js").read_text(encoding="utf-8"),
    isolate_styles=False,
)
"""The component, registered once, when the module is imported.

It is in the page itself, not in a shadow root, so that the browser checks and
`scripts/measure_memory.py` see the map as they see the other charts.
"""


def figure_text(fig: go.Figure) -> str:
    """The figure as the JSON text that the script draws, with no template.

    The figure comes from a cache that the sessions share, so it is not changed.

    Args:
        fig: The figure. Each trace has a `uid`, which the text keeps: plotly.js pairs
            the traces of two figures by it.
    """
    figure = fig.to_plotly_json()
    figure["layout"].pop("template", None)
    return str(pio.to_json(figure, validate=False, remove_uids=False))


def draw_points_map(
    fig: go.Figure, *, config: dict[str, Any], alt: str, countries: Collection[str]
) -> None:
    """Draw the points map; the next call of the page updates the same map.

    Args:
        fig: The figure of `charts.points_map`.
        config: The config of the charts, from `charts.chart_config`.
        alt: The accessible name of the map.
        countries: The codes of the countries that the reader picked, in any order. The
            map goes to them when they change, and to the start view when none is left.
    """
    COMPONENT(
        key="points_map",
        data={
            "figure": figure_text(fig),
            "looks": {
                "light": chart_template(False).to_plotly_json(),
                "dark": chart_template(True).to_plotly_json(),
            },
            "theme": "dark" if session_theme().dark else "light",
            "config": {
                **config,
                "displaylogo": False,
                "modeBarButtonsToRemove": CHART_BUTTONS_REMOVED,
            },
            "plotly": {
                "url": static_file_url(ensure_plotly_js()),
                "version": PLOTLY_JS_VERSION,
            },
            "alt": alt,
            "full_screen": {
                "open": gettext("Full screen"),
                "close": gettext("Close full screen"),
            },
            "countries": {
                "codes": sorted(countries),
                "box": countries_box(countries),
            },
            "loading": gettext("Loading the map"),
            "failure": gettext(
                "The map cannot be shown. To try again, change a filter or reload "
                "the page."
            ),
        },
    )
