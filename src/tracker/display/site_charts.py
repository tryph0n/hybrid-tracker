"""The charts of the front page in both themes, and the script that draws the one of the setting.

CSS cannot change the colours that plotly.js draws inside a chart, so the page
holds the figure of each chart in the light and in the dark theme, as data. The
light figure is drawn by a script of the chart, unless the theme script says
that the setting is dark. The theme script (`theme.js`) draws the dark figures at
load when the setting is dark, and draws the figures of the other theme again on
each change of the setting. A chart is drawn once at load, because a drawn map
loads its tiles.

If the theme script fails or is blocked, it has not set `pageTheme`, so the
script of each chart draws the light figure.
"""

import json
from collections.abc import Mapping
from typing import Any

import plotly.graph_objects as go

THEME_FILE = "theme.js"
"""The name of the theme script at the root of the site, read by each page."""

THEMES = ("light", "dark")
"""The names of the themes, the keys of the figures of a chart."""

THEME_SCRIPT = """(function () {
  var query = window.matchMedia("(prefers-color-scheme: dark)");
  function theme() {
    return query.matches ? "dark" : "light";
  }
  function draw(name) {
    document.querySelectorAll("[data-figures]").forEach(function (div) {
      var data = JSON.parse(document.getElementById(div.dataset.figures).textContent);
      Plotly.react(div, data[name].data, data[name].layout, data.config);
    });
  }
  query.addEventListener("change", function () {
    window.pageTheme = theme();
    draw(window.pageTheme);
  });
  if (query.matches) {
    document.addEventListener("DOMContentLoaded", function () {
      draw("dark");
    });
  }
  window.pageTheme = theme();
})();
"""
"""The theme script. It sets `pageTheme` last, so that a failure leaves it unset and the charts light."""


def chart_html(
    figures: Mapping[str, go.Figure], config: dict[str, Any], div_id: str
) -> str:
    """A chart as an HTML fragment: its element, its figures as data and the script of the light figure.

    Args:
        figures: The figure of each theme, by the names of `THEMES`.
        config: The Plotly config of the chart.
        div_id: The id of the element of the chart.
    """
    data_id = f"{div_id}-figures"
    figures_json = (
        "{"
        + ",".join(f'"{name}":{figures[name].to_json()}' for name in THEMES)
        + f',"config":{json.dumps({"responsive": True, **config})}}}'
    ).replace("<", "\\u003c")
    return (
        f'<div id="{div_id}" class="plotly-graph-div" data-figures="{data_id}" '
        'style="height:100%; width:100%;"></div>\n'
        f'<script type="application/json" id="{data_id}">{figures_json}</script>\n'
        '<script>if (window.pageTheme !== "dark") {'
        f'var data = JSON.parse(document.getElementById("{data_id}").textContent);'
        f'Plotly.newPlot("{div_id}", data.light.data, data.light.layout, data.config);'
        "}</script>"
    )
