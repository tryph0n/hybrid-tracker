"""The points map with the GNSS layer, drawn by a real MapLibre with no network.

The unit tests read the style; only a map tells that MapLibre accepts it, and that
the cells change with the zoom.
"""

import io
import re
from collections.abc import Callable, Iterator

import numpy as np
import pandas as pd
import pytest
from PIL import Image
from playwright.sync_api import Browser, Page, Route

from tracker import gnss_cells
from tracker.display import charts, gnss_coarse, gnss_look
from tracker.display.colours import blend
from tracker.paths import STATIC_DIR

HOST = "http://map.test"
WAIT_MS = 20_000
LAND = "#808080"
CENTRE_CELL = "841fb41ffffffff"
"""The small cell at the centre of its larger cell, west of Paris."""
CENTRE = (2.0025, 49.2005)
INCIDENT_CELL = "841fabdffffffff"
"""A small cell with data under the incident, too far for the hover of the centre."""
INCIDENT = (10.2061, 49.3411)
NO_DATA = (-6.0, 49.2)

MAP = "document.getElementById('map')._fullLayout.map._subplot.map"
DRAWN = f"""() => {{
    const plot = document.getElementById('map');
    const map = plot && plot._fullLayout && plot._fullLayout.map._subplot
        && {MAP};
    return !!map && map.isStyleLoaded() && map.areTilesLoaded()
        && map.getStyle().layers.filter((x) => x.id.startsWith('plotly-trace')).length > 2;
}}"""
"""True when the map has its cells, its hover trace and its incident."""
POSITION = (
    f"([lon, lat]) => {{ const p = {MAP}.project([lon, lat]); return [p.x, p.y]; }}"
)
HOVER = "() => [...document.querySelectorAll('.hovertext')].map((n) => n.textContent).join()"

OpenMap = Callable[..., Page]


def map_page(dark: bool, zoom: float) -> str:
    """The page of a map on a plain land, with one incident.

    The small cell at the centre is high (50.0%). With the six others of its larger
    cell, the sum is low (0.8%). The only other cell with data is under the incident.
    """
    names = gnss_cells.cell_ids()
    centre = names[CENTRE_CELL]
    parents = gnss_coarse.coarse_of()
    ids = np.append(np.flatnonzero(parents == parents[centre]), names[INCIDENT_CELL])
    rows = pd.DataFrame(
        {
            "cell_id": ids,
            "low_quality_count": np.where(ids == centre, 5_000, 0),
            "total_aircraft_count": np.where(ids == centre, 10_000, 100_000),
            "days_with_data": 30,
        }
    )
    basemap = {
        "version": 8,
        "sources": {},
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
    table = gnss_cells.read_table()
    layer = charts.GnssLayer(
        rows, f"{HOST}/{table['file']}", f"{HOST}/{table['coarse_file']}", basemap
    )
    theme = charts.theme_of(dark, "#ffffff", "#000000", "#888888")
    located = pd.DataFrame(
        {
            "cluster_id": ["1"],
            "lon": INCIDENT[0],
            "lat": INCIDENT[1],
            "date": pd.Timestamp("2026-01-01"),
            "title": "A drone over a port",
            "place": "Somewhere",
            "date_precision": "day",
            "geo_precision": "exact",
            "category_label": "Drone",
            "drone_presence_label": "",
            "attribution_label": "",
            "attributed_by_label": "",
            "actor_names": "",
        }
    )
    in_domain = pd.DataFrame({"cluster_id": ["1"], "value": [next(iter(theme.colors))]})
    fig = charts.points_map(located, in_domain, theme, "", "Font", layer)
    fig.update_layout(
        map={"zoom": zoom, "center": {"lon": CENTRE[0], "lat": CENTRE[1]}},
        width=800,
        height=600,
    )
    return str(fig.to_html(include_plotlyjs=True, div_id="map"))


@pytest.fixture
def open_map(browser: Browser) -> Iterator[OpenMap]:
    """Return a function that opens the map; a missing file answers 404."""
    context = browser.new_context(viewport={"width": 900, "height": 700})

    def open_one(dark: bool, zoom: float, missing: str = "") -> Page:
        def answer(route: Route) -> None:
            name = route.request.url.rsplit("/", 1)[-1]
            if name == "":
                route.fulfill(body=map_page(dark, zoom), content_type="text/html")
            elif name.endswith(".geojson") and name != missing:
                route.fulfill(path=STATIC_DIR / name)
            elif name.endswith(".pbf"):
                route.fulfill(body=b"")
            else:
                route.fulfill(status=404)

        page = context.new_page()
        page.route(re.compile(".*"), answer)
        page.goto(f"{HOST}/")
        page.wait_for_function(DRAWN, timeout=WAIT_MS)
        return page

    yield open_one
    context.close()


def position(page: Page, place: tuple[float, float]) -> tuple[float, float]:
    """The pixel of a place on the page."""
    box = page.locator(".maplibregl-canvas").bounding_box()
    assert box
    x, y = page.evaluate(POSITION, place)
    return box["x"] + x, box["y"] + y


def colour_at(page: Page, place: tuple[float, float]) -> tuple[int, ...]:
    """The colour that the reader sees at a place."""
    x, y = position(page, place)
    shot = page.screenshot(clip={"x": x, "y": y, "width": 1, "height": 1})
    return Image.open(io.BytesIO(shot)).convert("RGB").getpixel((0, 0))


def fill_on_land(level: gnss_look.Level, dark: bool) -> object:
    """The colour of a fill of the look over the land, with the rounding of a GPU."""
    look = gnss_look.look(dark)
    mixed = blend(look.fills[level], LAND, look.alpha)
    return pytest.approx([int(mixed[i : i + 2], 16) for i in (1, 3, 5)], abs=2)


def hover_at(page: Page, place: tuple[float, float]) -> str:
    """The text of the hover at a place."""
    x, y = position(page, place)
    page.mouse.move(x - 5, y - 5)
    page.mouse.move(x, y, steps=3)
    page.wait_for_selector(".hovertext", timeout=WAIT_MS)
    return str(page.evaluate(HOVER))


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize(("zoom", "level"), [(3.4, "low"), (3.5, "high")])
def test_the_map_draws_the_larger_cell_under_zoom_3_5_and_the_small_one_from_it(
    open_map, dark, zoom, level
):
    page = open_map(dark, zoom)

    assert colour_at(page, CENTRE) == fill_on_land(level, dark)
    assert colour_at(page, NO_DATA) == pytest.approx([128, 128, 128], abs=2)


@pytest.mark.parametrize("zoom", [2.7, 4])
def test_the_hover_gives_both_sizes_at_each_zoom_and_an_incident_wins(open_map, zoom):
    page = open_map(False, zoom)

    cell = hover_at(page, CENTRE)
    small, larger = cell.split("Larger cell around it, about 120 km")
    assert "GNSS cell of about 45 km" in small
    for text in ("50.0%", ": 5,000", ": 10,000", "Days with data: 30"):
        assert text in small
    for text in ("0.8%", ": 5,000", ": 610,000"):
        assert text in larger
    assert "Days with data" not in larger
    assert "A drone over a port" in hover_at(page, INCIDENT)


def test_with_no_file_of_the_larger_shapes_the_small_cells_the_incident_and_the_hover_work(
    open_map,
):
    page = open_map(False, 3.5, missing=gnss_cells.read_table()["coarse_file"])

    assert colour_at(page, CENTRE) == fill_on_land("high", False)
    assert "120 km" in hover_at(page, CENTRE)
    assert "A drone over a port" in hover_at(page, INCIDENT)
