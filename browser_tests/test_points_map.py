"""The points map stays in the page when its data change, in a real browser.

The plain tests (`tests/test_points_map.py`) read the data that the browser gets. These
tests read what the map draws from them, on a small app with invented incidents and no
network. One test reads the real Geography page, for its wiring.
"""

import json
import re
from collections.abc import Iterator

import pytest
from checks import watch
from plain_map import HOST, MAP, WAIT_MS, answer_map_file, hover_at, land_style
from playwright.sync_api import Browser, Page, Request, Route
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from tracker.display.plotly_file import ensure_plotly_js
from tracker.paths import STATIC_DIR

pytestmark = pytest.mark.xdist_group("checks")  # one worker: see `free_port`

STATIC_ROUTE = "/app/static/"
"""The address of `src/static/`, which only the real app serves."""

DRAWN = f"""() => {{
    const plot = document.querySelector('.st-key-points_map .js-plotly-plot');
    const map = plot && plot._fullLayout && plot._fullLayout.map._subplot
        && {MAP};
    if (!map || !map.isStyleLoaded() || !map.areTilesLoaded()) return null;
    const points = {{}};
    for (const point of map.queryRenderedFeatures()) {{
        if (point.layer.type !== 'circle') continue;
        const [, uid] = point.source.match(/^source-(.*)-circle$/);
        (points[uid] ??= []).push(point.properties.point_count ?? 1);
    }}
    Object.values(points).forEach((sizes) => sizes.sort());
    return {{
        points: Object.fromEntries(Object.entries(points).sort()),
        legend: [...plot.querySelectorAll('.legendtext')].map((n) => n.textContent),
        cells: 'gnss-small' in map.getStyle().sources,
    }};
}}"""
"""Read what the reader sees: the size of each disc of each trace, and the legend.

The points come from MapLibre, after its draw, not from the figure."""

KEEP = f"""() => {{
    window.kept = [document.querySelector('.js-plotly-plot'), {MAP}.getCanvas()];
}}"""
"""Keep the map of now, to compare it with the map after a change."""

SAME = f"""() => window.kept[0] === document.querySelector('.js-plotly-plot')
    && window.kept[1] === {MAP}.getCanvas()
    && window.kept.every((node) => node.isConnected)
    && document.querySelectorAll('.maplibregl-canvas').length === 1"""

VIEW = f"() => [{MAP}.getZoom(), {MAP}.getCenter().lng, {MAP}.getCenter().lat]"

AIR_AND_SABOTAGE = {
    "points": {"domain-air": [1, 3], "domain-sabotage": [1]},
    "legend": ["Air", "Sabotage"],
    "cells": False,
}
AIR = {"points": {"domain-air": [1, 3]}, "legend": ["Air"], "cells": False}
ESPIONAGE = {
    "points": {"domain-espionage": [1]},
    "legend": ["Espionage"],
    "cells": False,
}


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
        if url == f"{HOST}/land.json":
            route.fulfill(json=land_style(dark=False))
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
    """Zoom in and drag the map as a reader does, and return its new view."""
    before = page.evaluate(VIEW)
    canvas = page.locator(".maplibregl-canvas")
    canvas.hover()
    page.locator(".st-key-points_map [data-title='Zoom in']").click()
    page.wait_for_function(
        f"(zoom) => {MAP}.getZoom() > zoom && !{MAP}.isMoving()", arg=before[0]
    )
    box = canvas.bounding_box()
    assert box
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 40, y + 30, steps=5)
    page.mouse.up()
    page.wait_for_function(f"() => !{MAP}.isMoving()")
    after = page.evaluate(VIEW)
    assert all(new != old for new, old in zip(after, before, strict=True))
    return after


def choose(page: Page, name: str) -> None:
    """Choose a filter of the small app."""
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

    page.get_by_test_id("stCheckbox").get_by_text("Cells").click()
    shows(page, ESPIONAGE | {"cells": True})
    assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)

    page.get_by_test_id("stCheckbox").get_by_text("Cells").click()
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
    page.route(f"{HOST}/land.json", held.append)
    page.goto(address)
    with page.expect_request(f"{HOST}/land.json"):
        pass

    choose(page, "Air")
    page.locator("[data-test-script-state='notRunning']").wait_for()
    choose(page, "Espionage")
    page.locator("[data-test-script-state='notRunning']").wait_for()
    held[0].fulfill(json=land_style(dark=False))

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
