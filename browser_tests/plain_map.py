"""A points map on a plain land with invented incidents, drawn with no network.

The tests answer each file that such a map asks (`answer_map_file`), so a run needs no
tile service. The apps of `apps/` read this module too.
"""

from collections.abc import Iterable
from typing import Any

import pandas as pd
from playwright.sync_api import Page, Route

from tracker.display import gnss_look
from tracker.paths import STATIC_DIR

HOST = "http://map.test"
"""The address of the land: no server answers it."""

LAND = "#808080"
WAIT_MS = 20_000

MAP = "document.querySelector('.js-plotly-plot')._fullLayout.map._subplot.map"
"""The MapLibre map of the one points map of the page."""

POSITION = (
    f"([lon, lat]) => {{ const p = {MAP}.project([lon, lat]); return [p.x, p.y]; }}"
)
HOVER = "() => [...document.querySelectorAll('.hovertext')].map((n) => n.textContent).join()"


def land_style(dark: bool) -> dict[str, object]:
    """The style of a basemap that is one colour, with the layer that the cells need."""
    return {
        "version": 8,
        # plotly.js drops an empty object, and MapLibre refuses a style with no `sources`.
        "sources": {
            "unused": {
                "type": "geojson",
                "data": {"type": "Point", "coordinates": [0, 0]},
            }
        },
        "glyphs": HOST + "/{fontstack}/{range}.pbf",
        "layers": [
            {"id": "land", "type": "background", "paint": {"background-color": LAND}},
            {
                "id": gnss_look.look(dark).below,
                "type": "background",
                "paint": {"background-opacity": 0},
            },
        ],
    }


def basemap_name(dark: bool, language: str) -> str:
    """The name of the plain basemap of a theme and a language."""
    return f"land-{'dark' if dark else 'light'}-{language}"


def named_style(name: str) -> dict[str, Any]:
    """The style of a basemap whose first layer has the name of `basemap_name`."""
    style: dict[str, Any] = land_style(dark="dark" in name)
    style["layers"][0]["id"] = name
    return style


def incidents(
    rows: Iterable[tuple[str, str, float, float]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The two tables that `charts.points_map` reads, for invented incidents.

    Args:
        rows: The title, the domain label, the longitude and the latitude of each.
    """
    table = pd.DataFrame(rows, columns=["title", "value", "lon", "lat"])
    table["cluster_id"] = table.index.astype(str)
    located = table[["cluster_id", "title", "lon", "lat"]].assign(
        date=pd.Timestamp("2026-01-01"),
        place="Somewhere",
        date_precision="day",
        geo_precision="exact",
        category_label="Drone",
        drone_presence_label="",
        attribution_label="",
        attributed_by_label="",
        actor_names="",
    )
    return located, table[["cluster_id", "value"]]


def answer_map_file(route: Route) -> None:
    """Answer a request of the map: a file of `src/static/`, an empty font, else 404."""
    name = route.request.url.rsplit("/", 1)[-1]
    if name.endswith(".pbf"):
        route.fulfill(body=b"")
    elif (STATIC_DIR / name).is_file():
        route.fulfill(path=STATIC_DIR / name)
    else:
        route.fulfill(status=404)


def position(page: Page, place: tuple[float, float]) -> tuple[float, float]:
    """The pixel of a place on the page."""
    box = page.locator(".maplibregl-canvas").bounding_box()
    assert box
    x, y = page.evaluate(POSITION, place)
    return box["x"] + x, box["y"] + y


def hover_at(page: Page, place: tuple[float, float]) -> str:
    """The text of the hover at a place."""
    x, y = position(page, place)
    page.mouse.move(x - 5, y - 5)
    page.mouse.move(x, y, steps=3)
    page.wait_for_selector(".hovertext", timeout=WAIT_MS)
    return str(page.evaluate(HOVER))
