"""The charts of the front page in both themes, and the script that applies the theme of the page.

CSS cannot change the colours that plotly.js draws inside a chart, so the page
holds the figure of each chart in the light and in the dark theme, as data. The
light figure is drawn by a script of the chart, unless the theme script says
that the theme of the page is dark.

The theme of the page is the choice of the visitor, kept in the local storage
under `THEME_KEY` (`light` or `dark`), or the system setting when there is no
choice or any other value (System). The theme script (`theme.js`) runs in the
head with no `async` or `defer`, so it applies the choice before the first
paint: it sets `data-theme` on `<html>` for Light or Dark, which the style sheet
reads (see `site.style_sheet`), and sets `pageTheme` to the theme that the page
shows, so that the charts are drawn in it. It draws the dark figures at load
when the theme is dark. A chart is drawn once at load, because a drawn map
loads its tiles. Until `DOMContentLoaded`, `pageTheme` keeps the value that it
had at the first run, so that each chart script acts on the same theme even
when a choice is made while the page loads; the script then draws again the
charts that the theme of that moment needs.

Each chart keeps the theme that it shows (`shown`) and the promise of its last
draw (`drawing`). A draw starts only when the last draw of that chart has
settled, and it draws the theme of that moment, so a choice made while a map
loads its style, or two choices in a short time, never start a second draw
on a map that is still loading: that loses the points of the map.

The script gives one entry, `chooseTheme(name)` (`system`, `light` or `dark`),
that applies a choice at once, draws the figures of the new theme again with no
reload, and keeps the choice: it writes the key, or removes it for System. The
script writes nothing at load. A change of the system setting redraws the
charts only with System. The page applies the stored choice again on a
`pageshow` event with `persisted` true, because a page restored from the
back/forward cache still shows the theme that it had when it was left. When the
local storage cannot be read or written, the page follows the system setting
and a choice applies to the open page only.

The script also runs on the Data and privacy pages, which have no chart, so it
draws nothing there. It keeps the control of the theme in the band
(`THEME_CONTROL_ID`) in step with the choice: it sets the value of the control
at load and on each choice or restored page, and calls `chooseTheme` when the
visitor changes the control. It sets `data-theme-script` on `<html>` when it has
run to its end, and the style sheet shows the control only then, because the
control cannot work without the script.

If the theme script fails or is blocked, it has not set `pageTheme` or
`data-theme`, so the style sheet gives the colours of the system setting and the
script of each chart draws the light figure.
"""

import json
from collections.abc import Mapping
from string import Template
from typing import Any

import plotly.graph_objects as go

from tracker.display.pages import THEME_KEY

THEME_FILE = "theme.js"
"""The name of the theme script at the root of the site, read by each page."""

THEME_CONTROL_ID = "theme-choice"
"""The id of the control of the theme in the band of each page, which the theme script keeps in step with the choice."""

THEMES = ("light", "dark")
"""The names of the themes, the keys of the figures of a chart."""

THEME_SCRIPT = Template("""(function () {
  var key = $key;
  var root = document.documentElement;
  var query = window.matchMedia("(prefers-color-scheme: dark)");
  var choice = "system";
  var ready = false;
  var control = null;
  function read() {
    try {
      var value = window.localStorage.getItem(key);
      choice = value === "light" || value === "dark" ? value : "system";
    } catch (error) {}
  }
  function write() {
    try {
      if (choice === "system") {
        window.localStorage.removeItem(key);
      } else {
        window.localStorage.setItem(key, choice);
      }
    } catch (error) {}
  }
  function theme() {
    return choice === "system" ? (query.matches ? "dark" : "light") : choice;
  }
  function draw() {
    if (!ready) {
      return;
    }
    document.querySelectorAll("[data-figures]").forEach(function (div) {
      function next() {
        var name = theme();
        if (name === div.shown) {
          return undefined;
        }
        div.shown = name;
        var data = JSON.parse(document.getElementById(div.dataset.figures).textContent);
        return Plotly.react(div, data[name].data, data[name].layout, data.config);
      }
      div.drawing = Promise.resolve(div.drawing).then(next, next);
    });
  }
  function show() {
    if (control) {
      control.value = choice;
    }
  }
  function apply() {
    if (choice === "system") {
      root.removeAttribute("data-theme");
    } else {
      root.setAttribute("data-theme", choice);
    }
    if (ready || window.pageTheme === undefined) {
      window.pageTheme = theme();
    }
    show();
    draw();
  }
  window.chooseTheme = function (name) {
    choice = name === "light" || name === "dark" ? name : "system";
    write();
    apply();
  };
  query.addEventListener("change", function () {
    if (choice === "system") {
      apply();
    }
  });
  window.addEventListener("pageshow", function (event) {
    if (event.persisted) {
      read();
      apply();
    }
  });
  document.addEventListener("DOMContentLoaded", function () {
    ready = true;
    control = document.getElementById($control_id);
    if (control) {
      control.addEventListener("change", function () {
        window.chooseTheme(control.value);
      });
    }
    show();
    window.pageTheme = theme();
    draw();
  });
  read();
  apply();
  root.setAttribute("data-theme-script", "");
})();
""").substitute(key=json.dumps(THEME_KEY), control_id=json.dumps(THEME_CONTROL_ID))
"""The theme script. At load it sets `pageTheme`, then `data-theme-script` last, so that a failure leaves the charts light and the control hidden."""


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
        f'const div = document.getElementById("{div_id}");'
        f'const data = JSON.parse(document.getElementById("{data_id}").textContent);'
        'div.shown = "light";'
        "div.drawing = Plotly.newPlot(div, data.light.data, data.light.layout, data.config);"
        "}</script>"
    )
