"""The points map stays in the page when its data change, in a real browser.

The plain tests (`tests/test_points_map.py`) read the data that the browser gets. These
tests read what the map draws from them, on a small app with invented incidents and no
network. One test reads the real Geography page, for its wiring.
"""

import json
import re
from collections.abc import Callable, Iterator

import pytest
from checks import watch
from plain_map import HOST, MAP, WAIT_MS, answer_map_file, hover_at, named_style
from playwright.sync_api import Browser, Page, Request, Route, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from tracker.display.plotly_file import ensure_plotly_js
from tracker.paths import STATIC_DIR

pytestmark = pytest.mark.xdist_group("checks")  # one worker: see `free_port`

STATIC_ROUTE = "/app/static/"
"""The address of `src/static/`, which only the real app serves."""

PLOTLY_FILE = re.compile(f"{STATIC_ROUTE}plotly-")

DRAWN = f"""() => {{
    const plot = document.querySelector('.st-key-points_map .js-plotly-plot');
    const map = plot && plot._fullLayout && plot._fullLayout.map._subplot
        && {MAP};
    const style = map && map.getStyle();
    if (!style || !style.layers.length) return null;
    const points = {{}};
    for (const point of map.queryRenderedFeatures()) {{
        if (point.layer.type !== 'circle') continue;
        const [, uid] = point.source.match(/^source-(.*)-circle$/);
        (points[uid] ??= []).push(point.properties.point_count ?? 1);
    }}
    Object.values(points).forEach((sizes) => sizes.sort());
    const entries = [...plot.querySelectorAll('.legend .traces')];
    const names = (some) => some.map((n) => n.querySelector('.legendtext').textContent);
    return {{
        points: Object.fromEntries(Object.entries(points).sort()),
        legend: names(entries),
        cells: 'gnss-small' in style.sources,
        hidden: names(entries.filter((n) => getComputedStyle(n).opacity < 1)),
        basemap: style.layers[0].id,
    }};
}}"""
"""Read what the reader sees: the size of each disc of each trace, and the legend.

The points come from MapLibre, after its draw, not from the figure. `hidden` holds the
entries that the legend shows as hidden, and `basemap` the first layer of the style."""

KEEP = f"""() => {{
    window.kept = [document.querySelector('.js-plotly-plot'), {MAP}.getCanvas()];
}}"""
"""Keep the map of now, to compare it with the map after a change."""

SAME = f"""() => window.kept[0] === document.querySelector('.js-plotly-plot')
    && window.kept[1] === {MAP}.getCanvas()
    && window.kept.every((node) => node.isConnected)
    && document.querySelectorAll('.maplibregl-canvas').length === 1"""

VIEW = f"""() => {{
    const map = {MAP};
    return [map.getZoom(), ...map.getCenter().toArray(), map.getBearing(), map.getPitch()];
}}"""

PLAIN = {"cells": False, "hidden": [], "basemap": "land-light-en"}
AIR_AND_SABOTAGE = {
    "points": {"domain-air": [1, 3], "domain-sabotage": [1]},
    "legend": ["Air", "Sabotage"],
} | PLAIN
AIR = {"points": {"domain-air": [1, 3]}, "legend": ["Air"]} | PLAIN
ESPIONAGE = {"points": {"domain-espionage": [1]}, "legend": ["Espionage"]} | PLAIN
SABOTAGE_HIDDEN = AIR_AND_SABOTAGE | {
    "points": {"domain-air": [1, 3]},
    "hidden": ["Sabotage"],
}

BASEMAPS = re.compile(f"^{HOST}/land-")


def basemap_of(url: str) -> str:
    """The name of the basemap of a style file."""
    return url.removeprefix(f"{HOST}/").removesuffix(".json")


@pytest.fixture(scope="module")
def address(serve) -> str:
    """The address of the small app, with the plotly.js file in `src/static/`."""
    ensure_plotly_js()
    return serve("points_map_app.py")


@pytest.fixture
def page(browser: Browser, address: str) -> Iterator[Page]:
    """A page that asks nothing outside the app, except the land of `plain_map`."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})

    def answer(route: Route) -> None:
        url = route.request.url
        if BASEMAPS.match(url):
            route.fulfill(json=named_style(basemap_of(url)))
        elif STATIC_ROUTE in url:
            route.fulfill(path=STATIC_DIR / url.partition(STATIC_ROUTE)[2])
        else:
            answer_map_file(route)

    page = context.new_page()
    page.route(re.compile(f"^{HOST}/|{STATIC_ROUTE}"), answer)
    yield page
    context.close()


def shows(page: Page, expected: dict) -> None:
    """Wait until the map shows these points and this legend, else fail with what it shows."""
    is_shown = (
        "(expected) => { const now = (" + DRAWN + ")();"
        "return now !== null && JSON.stringify(now) === expected; }"
    )
    try:
        page.wait_for_function(
            is_shown, arg=json.dumps(expected, separators=(",", ":")), timeout=WAIT_MS
        )
    except PlaywrightTimeout:
        assert page.evaluate(DRAWN) == expected
        raise


def move_the_map(page: Page) -> list[float]:
    """Zoom in, drag and turn the map as a reader does, and return its new view."""
    before = page.evaluate(VIEW)
    canvas = page.locator(".maplibregl-canvas")
    canvas.hover()
    button(page, "Zoom in").click()
    page.wait_for_function(
        f"(zoom) => {MAP}.getZoom() > zoom && !{MAP}.isMoving()", arg=before[0]
    )
    box = canvas.bounding_box()
    assert box
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    for mouse_button in ("left", "right"):  # the right button turns and tilts the map
        page.mouse.move(x, y)
        page.mouse.down(button=mouse_button)
        page.mouse.move(x + 40, y - 30, steps=5)
        page.mouse.up(button=mouse_button)
        page.wait_for_function(f"() => !{MAP}.isMoving()")
    after = page.evaluate(VIEW)
    assert all(new != old for new, old in zip(after, before, strict=True))
    return after


def choose(page: Page, name: str) -> None:
    """Choose a filter or a language of the small app."""
    page.get_by_test_id("stRadio").get_by_text(name, exact=True).click()


def test_the_map_stays_with_its_view_and_shows_the_points_of_each_filter(page, address):
    events = watch(page)
    asked: list[Request] = []
    page.on("request", asked.append)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    page.evaluate(KEEP)
    view = move_the_map(page)

    choose(page, "Air")
    shows(page, AIR)
    assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)

    choose(page, "Espionage")
    shows(page, ESPIONAGE)
    assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)

    toggle_cells(page)
    shows(page, ESPIONAGE | {"cells": True})
    assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)

    toggle_cells(page)
    shows(page, ESPIONAGE)
    assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)

    choose(page, "Air and sabotage")
    shows(page, AIR_AND_SABOTAGE)
    assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)

    assert events == []
    hosts = {request.url.split("/")[2] for request in asked if "//" in request.url}
    assert hosts == {address.split("/")[2], HOST.split("/")[2]}


def test_the_last_of_two_quick_changes_is_shown_when_the_first_draw_is_slow(
    page, address
):
    held: list[Route] = []
    page.route(BASEMAPS, held.append)
    with page.expect_request(BASEMAPS):
        page.goto(address)

    choose(page, "Air")
    page.locator("[data-test-script-state='notRunning']").wait_for()
    choose(page, "Espionage")
    page.locator("[data-test-script-state='notRunning']").wait_for()
    held[0].fulfill(json=named_style("land-light-en"))

    shows(page, ESPIONAGE)


def test_the_map_comes_back_after_a_filter_with_no_point(page, address):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)

    choose(page, "No incident")
    page.get_by_text("No incident at a place").wait_for()
    assert page.locator(".js-plotly-plot").count() == 0
    choose(page, "Air")

    shows(page, AIR)
    assert events == []


def test_the_map_takes_the_width_of_a_smaller_window(page, address):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)

    page.set_viewport_size({"width": 500, "height": 900})

    page.wait_for_function(
        """() => {
            const element = document.querySelector('.st-key-points_map');
            const canvas = element.querySelector('.maplibregl-canvas');
            const [outer, map] = [element, canvas].map((n) => n.getBoundingClientRect());
            return outer.width < 500 && map.right <= outer.right
                && map.width > 0.9 * outer.width;
        }""",
        timeout=WAIT_MS,
    )


def button(page: Page, name: str):
    """A button of the map, by the name that the reader gets."""
    return page.locator(f".st-key-points_map [data-title='{name}']")


def toggle_cells(page: Page) -> None:
    page.get_by_test_id("stCheckbox").get_by_text("Cells").click()


def click_entry(page: Page, name: str) -> None:
    """Click an entry of the legend: it hides the points, or shows them again."""
    page.locator(".legend .traces", has_text=name).locator(".legendtoggle").click()


def test_the_language_and_the_theme_change_the_basemap_and_keep_the_view(page, address):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    view = move_the_map(page)

    choose(page, "fr")
    shows(page, AIR_AND_SABOTAGE | {"basemap": "land-light-fr"})
    assert page.evaluate(VIEW) == view
    expect(button(page, "Vue de départ")).to_have_count(1)
    expect(button(page, "Reset view")).to_have_count(0)

    page.emulate_media(color_scheme="dark")
    choose(page, "Air")
    shows(page, AIR | {"basemap": "land-dark-fr"})
    assert page.evaluate(VIEW) == view

    page.emulate_media(color_scheme="light")
    choose(page, "en")
    shows(page, AIR)
    assert page.evaluate(VIEW) == view
    expect(button(page, "Reset view")).to_have_count(1)
    assert events == []


def test_the_reset_button_goes_to_the_start_view_after_a_change_of_language(
    page, address
):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    start = page.evaluate(VIEW)
    move_the_map(page)
    at_start = f"(start) => JSON.stringify(({VIEW})()) === JSON.stringify(start)"

    choose(page, "fr")
    shows(page, AIR_AND_SABOTAGE | {"basemap": "land-light-fr"})
    page.locator(".maplibregl-canvas").hover()
    button(page, "Vue de départ").click()
    page.wait_for_function(at_start, arg=start)

    move_the_map(page)
    choose(page, "en")
    shows(page, AIR_AND_SABOTAGE)
    page.locator(".maplibregl-canvas").hover()
    button(page, "Reset view").click()
    page.wait_for_function(at_start, arg=start)


def test_a_hidden_legend_entry_stays_hidden_until_the_reader_shows_it(page, address):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    click_entry(page, "Sabotage")
    shows(page, SABOTAGE_HIDDEN)

    choose(page, "Air")
    shows(page, AIR)
    choose(page, "Air and sabotage")
    shows(page, SABOTAGE_HIDDEN)

    toggle_cells(page)
    shows(page, SABOTAGE_HIDDEN | {"cells": True})
    toggle_cells(page)
    shows(page, SABOTAGE_HIDDEN)

    page.emulate_media(color_scheme="dark")
    toggle_cells(page)
    shows(page, SABOTAGE_HIDDEN | {"cells": True, "basemap": "land-dark-en"})

    choose(page, "fr")
    shows(page, SABOTAGE_HIDDEN | {"cells": True, "basemap": "land-dark-fr"})

    click_entry(page, "Sabotage")
    shows(page, AIR_AND_SABOTAGE | {"cells": True, "basemap": "land-dark-fr"})
    assert events == []


@pytest.mark.parametrize(
    "answer_tile",
    [
        pytest.param(lambda route: route.abort(), id="refused"),
        pytest.param(lambda route: None, id="no-answer"),
    ],
)
def test_the_points_show_and_follow_each_change_when_no_tile_comes(
    page, address, answer_tile: Callable[[Route], None]
):
    def with_tiles(route: Route) -> None:
        style = named_style(basemap_of(route.request.url))
        tiles = [HOST + "/tile/{z}/{x}/{y}.png"]
        style["sources"]["sea"] = {"type": "raster", "tiles": tiles}
        style["layers"].append({"id": "sea", "type": "raster", "source": "sea"})
        route.fulfill(json=style)

    page.route(BASEMAPS, with_tiles)
    page.route(f"{HOST}/tile/**", answer_tile)
    with page.expect_request(f"{HOST}/tile/**"):
        page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    choose(page, "fr")
    shows(page, AIR_AND_SABOTAGE | {"basemap": "land-light-fr"})
    choose(page, "en")
    shows(page, AIR_AND_SABOTAGE)

    click_entry(page, "Sabotage")
    shows(page, SABOTAGE_HIDDEN)
    choose(page, "fr")
    shows(page, SABOTAGE_HIDDEN | {"basemap": "land-light-fr"})
    choose(page, "Air")
    shows(page, AIR | {"basemap": "land-light-fr"})


@pytest.mark.parametrize(
    ("file", "answer"),
    [
        pytest.param(PLOTLY_FILE, lambda route: route.abort(), id="plotly-refused"),
        pytest.param(
            PLOTLY_FILE,
            lambda route: route.fulfill(body="<html>", content_type="text/javascript"),
            id="plotly-another-file",
        ),
        pytest.param(
            PLOTLY_FILE,
            lambda route: route.fulfill(
                body="window.Plotly = {version: '4.3.0'}",
                content_type="text/javascript",
            ),
            id="plotly-another-version",
        ),
        pytest.param(
            BASEMAPS, lambda route: route.fulfill(status=404), id="no-basemap-file"
        ),
        pytest.param(
            BASEMAPS,
            lambda route: route.fulfill(body="<html>"),
            id="basemap-another-file",
        ),
    ],
)
def test_a_text_takes_the_place_of_the_map_until_its_files_load(
    page, address, file: re.Pattern[str], answer: Callable[[Route], None]
):
    failure = page.locator(".st-key-points_map").get_by_role("status")
    page.route(file, answer)
    page.goto(address)
    expect(failure).to_contain_text("The map cannot be shown.", timeout=WAIT_MS)
    expect(page.get_by_role("figure")).to_have_count(0)
    page.unroute(file)

    choose(page, "Air")

    shows(page, AIR)
    expect(failure).to_be_empty()
    expect(page.get_by_role("figure", name="Map of the incidents")).to_be_visible()


def test_a_map_that_cannot_follow_gives_way_to_the_text_and_comes_back(page, address):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    view = move_the_map(page)
    page.route(BASEMAPS, lambda route: route.abort())

    choose(page, "fr")
    expect(page.get_by_text("The map cannot be shown.")).to_be_visible()
    expect(page.locator(".maplibregl-canvas")).to_be_hidden()
    page.unroute(BASEMAPS)
    choose(page, "Air")

    shows(page, AIR | {"basemap": "land-light-fr"})
    expect(page.locator(".maplibregl-canvas")).to_be_visible()
    assert page.evaluate(VIEW) == view


def test_a_title_that_holds_html_is_text_in_the_hover_and_does_not_run(page, address):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)

    hover = hover_at(page, (0.0, 50.0))

    assert "<img src=x" in hover
    assert page.locator(".st-key-points_map img").count() == 0
    assert page.title() != "ran"


def shown_with(page: Page, name: str) -> int:
    """Wait until the map has this name and as many points as its heading says.

    Returns:
        The number of points.
    """
    page.wait_for_function(
        """(name) => {
            const map = document.querySelector('.st-key-points_map [role=figure]');
            const plot = document.querySelector('.st-key-points_map .js-plotly-plot');
            const heading = [...document.querySelectorAll('h3')].find(
                (node) => node.textContent.includes('at a place'));
            if (!map || map.ariaLabel !== name || !plot || !heading) return false;
            const points = plot._fullData.reduce(
                (sum, trace) => sum + (trace.lat ?? []).filter(Number.isFinite).length, 0);
            return points === Number.parseInt(heading.textContent.replace(',', ''));
        }""",
        arg=name,
        timeout=WAIT_MS,
    )
    assert page.get_by_role("figure", name=name, exact=True).count() == 1
    return int(
        page.evaluate(
            """() => document.querySelector('.st-key-points_map .js-plotly-plot')
                ._fullData.reduce((sum, trace) => sum + (trace.lat ?? []).filter(Number.isFinite).length, 0)"""
        )
    )


def test_the_geography_page_keeps_its_map_when_the_period_and_the_layer_change(
    open_page,
):
    plain = "Map of the incidents at a place, coloured by domain"
    with open_page("map", "lang=en", name="points-map-stays") as page:
        first = shown_with(page, plain)
        page.evaluate(KEEP)
        view = move_the_map(page)

        page.locator(".st-key-period").get_by_role("combobox").click()
        page.get_by_role("option", name="Last 90 days").click()
        # Not by its role: the open list of the filter hides the page from the roles.
        all_time = page.locator("h3", has_text=f"{first} incidents at a place")
        all_time.wait_for(state="hidden")
        assert 0 < shown_with(page, plain) < first
        page.locator(".st-key-gnss_layer label").click()
        shown_with(page, f"{plain}, with GNSS interference")
        page.locator(".st-key-gnss_layer label").click()
        shown_with(page, plain)
        page.locator(".st-key-period").get_by_role("combobox").click()
        page.get_by_role("option", name="All time").click()
        all_time.wait_for()
        assert shown_with(page, plain) == first

        assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)
