"""The points map stays in the page when its data change, in a real browser.

The plain tests (`tests/test_points_map.py`) read the data that the browser gets. These
tests read what the map draws from them, on a small app with invented incidents and no
network. Two tests read the real Geography page, for its wiring.
"""

import base64
import io
import math
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from itertools import groupby
from pathlib import Path
from typing import Any

import pypdfium2
import pytest
from checks import background_of, colour_of, watch
from PIL import Image, ImageChops, ImageFilter
from plain_map import HOST, LAND, MAP, WAIT_MS, answer_map_file, hover_at, named_style
from playwright.sync_api import Browser, FloatRect, Page, Request, Route, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app import points_map
from app.print_charts import LAYERS as PRINT_CHARTS_LAYERS
from tracker.display.charts import countries_box
from tracker.display.plotly_file import ensure_plotly_js
from tracker.paths import STATIC_DIR

pytestmark = pytest.mark.xdist_group("checks")  # one worker: see `free_port`

STATIC_ROUTE = "/app/static/"
"""The address of `src/static/`, which only the real app serves."""

PLOTLY_FILE = re.compile(f"{STATIC_ROUTE}plotly-")

DRAWN = f"""() => {{
    const pictures = document.querySelectorAll('.st-key-points_map .js-plotly-plot');
    const plot = pictures[0];
    if (pictures.length !== 1 || plot.closest('[aria-busy=true]')) return null;
    const map = plot._fullLayout && plot._fullLayout.map._subplot && {MAP};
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
"""Read what the reader sees when no draw runs: the size of each disc of each trace, and
the legend. Nothing while a draw runs, or with a picture of a former map.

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


COVERED = ".st-key-points_map [inert] + .js-plotly-plot[inert]"
"""The map under the picture of its former state."""


def basemap_of(url: str) -> str:
    """The name of the basemap of a style file."""
    return url.removeprefix(f"{HOST}/").removesuffix(".json")


def style_with_tiles(route: Route) -> None:
    """Answer a style file with a basemap that also has tiles and the sign of a town.

    MapLibre fades a sign in, as it does with a name, after the end of `Plotly.react`.
    """
    name = basemap_of(route.request.url)
    style = named_style(name)
    tiles = [f"{HOST}/tile/{name}/{{z}}/{{x}}/{{y}}.png"]
    style["sources"]["sea"] = {"type": "raster", "tiles": tiles}
    town = f"{HOST}/tile/town.json"
    style["sources"]["town"] = {"type": "geojson", "data": town}
    style["sprite"] = f"{HOST}/sprite"
    style["layers"] += [
        {"id": "sea", "type": "raster", "source": "sea"},
        {
            "id": "town",
            "type": "symbol",
            "source": "town",
            "layout": {"icon-image": "town"},
        },
    ]
    route.fulfill(json=style)


def answer_square(route: Route, side: int, colour: str) -> None:
    """Answer an image file with a square of one colour."""
    square = io.BytesIO()
    Image.new("RGB", (side, side), colour).save(square, "png")
    route.fulfill(body=square.getvalue(), content_type="image/png")


SCRIPT = Path(points_map.__file__).with_suffix(".js").read_text(encoding="utf-8")
[LONGEST_WAIT_MS] = re.findall(
    r"^const LONGEST_WAIT_MS = (\d+);$", SCRIPT, re.MULTILINE
)
"""The longest time of a draw, read from the script: a copy could differ from it."""

NO_LIMIT = f"""
    const {{ setTimeout: wait }} = window;
    window.setTimeout = (work, ms, ...rest) =>
        wait(work, ms === {LONGEST_WAIT_MS} ? 60000 : ms, ...rest);
"""
"""Make the longest time of a draw longer: on a slow machine, it would end a draw before
`Tiles.release`."""


class Tiles:
    """The files of a map with tiles, with a wait on demand.

    The tiles have one colour for each language.
    """

    SLOW = re.compile("/tile/|/gnss-")

    def __init__(self, page: Page) -> None:
        self.page = page
        self.waiting: list[Route] = []
        self.held: re.Pattern[str] | None = None
        page.add_init_script(NO_LIMIT)
        page.route(f"{HOST}/**", self.answer)

    def answer(self, route: Route) -> None:
        """Answer a request, or keep it for `release`."""
        url = route.request.url
        if self.held and self.held.search(url):
            self.waiting.append(route)
        elif BASEMAPS.match(url):
            style_with_tiles(route)
        elif url.endswith("/town.json"):
            route.fulfill(json={"type": "Point", "coordinates": [6, 46]})
        elif "/tile/" in url:
            answer_square(route, 256, "#b0c4de" if "-en/" in url else "#d8bfd8")
        elif url.endswith("sprite.json"):
            town = {"x": 0, "y": 0, "width": 40, "height": 40, "pixelRatio": 1}
            route.fulfill(json={"town": town})
        elif url.endswith("sprite.png"):
            answer_square(route, 40, "#222222")
        else:
            answer_map_file(route)

    def keep_the_map_busy(self) -> None:
        """Drag the map to tiles that do not answer: no draw ends before `release`."""
        self.held = self.SLOW
        x, y = press(self.page)
        with self.page.expect_request(f"{HOST}/tile/**"):
            self.page.mouse.move(x + 200, y, steps=5)
        self.page.wait_for_timeout(300)  # a map that rests does not slide on
        self.page.mouse.up()
        # The buttons of the map fade out when the mouse and the focus leave it.
        self.page.mouse.move(0, 0)
        self.page.evaluate("() => document.activeElement.blur()")
        expect(self.page.locator(".modebar-group").first).to_have_css("opacity", "0")

    def release(self) -> None:
        """Answer the requests that wait, and the next ones at once."""
        self.held = None
        for route in self.waiting:
            self.answer(route)
        self.waiting.clear()


MARK = """() => {
    const mark = document.createElement("div");
    mark.style = "position: fixed; inset: 0 auto auto 0; width: 8px; height: 8px;"
        + "background: rgb(255, 0, 0); z-index: 2147483647";
    document.body.append(mark);
}"""
"""Put a red mark in the corner of the page: a frame that has it shows the page of now."""


@contextmanager
def filmed(page: Page) -> Iterator[list[Image.Image]]:
    """Give the list that gets, at the end, each frame of the page that the browser drew.

    The first frame shows the page at the start, and the last one the page at the end.
    """
    frames: list[Image.Image] = []
    taken: list[tuple[float, Image.Image]] = []
    session = page.context.new_cdp_session(page)

    def keep(event: dict) -> None:
        frame = Image.open(io.BytesIO(base64.b64decode(event["data"]))).convert("RGB")
        taken.append((event["metadata"]["timestamp"], frame))
        session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

    def wait_for_a_frame(is_it: Callable[[Image.Image], bool]) -> None:
        deadline = time.monotonic() + WAIT_MS / 1000
        while not any(is_it(frame) for _, frame in taken):
            assert time.monotonic() < deadline, "the browser gave no such frame"
            page.wait_for_timeout(50)

    session.on("Page.screencastFrame", keep)
    session.send("Page.startScreencast", {"format": "png"})
    wait_for_a_frame(lambda frame: True)
    yield frames
    page.evaluate(MARK)
    wait_for_a_frame(lambda frame: frame.getpixel((2, 2)) == (255, 0, 0))
    session.send("Page.stopScreencast")
    # The browser can give two frames in the wrong order.
    frames += [frame for _, frame in sorted(taken, key=lambda one: one[0])]


def look_alike(one: Image.Image, other: Image.Image) -> bool:
    """True when a reader sees no difference: the rounding of a colour is not one."""
    difference = ImageChops.difference(one, other)
    return difference.point(lambda value: 255 * (value > 16)).getbbox() is None


def corners(box: FloatRect) -> tuple[int, int, int, int]:
    """The left, top, right and bottom pixels that hold a box of the page."""
    right, bottom = box["x"] + box["width"], box["y"] + box["height"]
    return int(box["x"]), int(box["y"]), math.ceil(right), math.ceil(bottom)


def hide_in(frame: Image.Image, box: FloatRect) -> Image.Image:
    """A copy of a frame with a black box, for a part that the test does not compare."""
    copy = frame.copy()
    copy.paste(0, corners(box))
    return copy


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
    """Wait until the map shows these parts of `DRAWN`, else fail with what it shows."""
    is_shown = f"""(expected) => {{
        const now = ({DRAWN})();
        return now !== null && Object.entries(expected).every(
            ([part, value]) => JSON.stringify(now[part]) === JSON.stringify(value));
    }}"""
    try:
        page.wait_for_function(is_shown, arg=expected, timeout=WAIT_MS)
    except PlaywrightTimeout:
        now = page.evaluate(DRAWN)
        assert now and {part: now[part] for part in expected} == expected
        raise


def figure(page: Page):
    """The place of the map, as a screen reader finds it."""
    return page.locator(".st-key-points_map [role=figure]")


def sign(page: Page):
    """The text over the map, or in its place."""
    return page.locator(".st-key-points_map [role=status]")


def press(page: Page, mouse_button: str = "left") -> tuple[float, float]:
    """Press a button of the mouse on the middle of the map, and return the place."""
    box = figure(page).bounding_box()
    assert box
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down(button=mouse_button)
    return x, y


def drag(page: Page, right: int, down: int, mouse_button: str = "left") -> None:
    """Drag from the middle of the map, by a number of pixels."""
    x, y = press(page, mouse_button)
    page.mouse.move(x + right, y + down, steps=5)
    page.mouse.up(button=mouse_button)


def move_the_map(page: Page) -> list[float]:
    """Zoom in, drag and turn the map as a reader does, and return its new view."""
    before = page.evaluate(VIEW)
    canvas = page.locator(".maplibregl-canvas")
    canvas.hover()
    button(page, "Zoom in").click()
    page.wait_for_function(
        f"(zoom) => {MAP}.getZoom() > zoom && !{MAP}.isMoving()", arg=before[0]
    )
    for mouse_button in ("left", "right"):  # the right button turns and tilts the map
        drag(page, 40, -30, mouse_button)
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


def wait_for_the_app(page: Page) -> None:
    page.locator("[data-test-script-state='notRunning']").wait_for()


def test_a_slow_first_map_keeps_its_place_and_shows_the_last_of_two_quick_changes(
    page, address
):
    held: list[Route] = []
    page.route(BASEMAPS, held.append)
    with page.expect_request(BASEMAPS):
        page.goto(address)

    expect(sign(page)).to_have_text("Loading the map")
    place = figure(page).bounding_box()
    choose(page, "Air")
    wait_for_the_app(page)
    choose(page, "Espionage")
    wait_for_the_app(page)
    held[0].fulfill(json=named_style("land-light-en"))

    shows(page, ESPIONAGE)
    expect(sign(page)).to_be_empty()
    assert figure(page).bounding_box() == place


@pytest.mark.parametrize(
    "change, expected",
    [
        pytest.param(lambda page: choose(page, "Air"), AIR, id="filter"),
        pytest.param(
            lambda page: toggle_cells(page),
            AIR_AND_SABOTAGE | {"cells": True},
            id="cells",
        ),
        pytest.param(
            lambda page: choose(page, "fr"),
            AIR_AND_SABOTAGE | {"basemap": "land-light-fr"},
            id="language",
        ),
    ],
)
def test_the_reader_sees_the_old_map_until_the_new_one_is_drawn(
    page, address, change: Callable[[Page], None], expected: dict
):
    tiles = Tiles(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    tiles.keep_the_map_busy()
    # Streamlit makes the elements of a slow run paler, the old map among them.
    page.add_style_tag(
        content="[data-stale] { opacity: 1 !important; transition: none !important }"
    )

    with filmed(page) as frames:
        change(page)
        expect(sign(page)).to_have_text("Loading the map")
        over_the_map = sign(page).bounding_box()
        tiles.release()
        shows(page, expected)
        expect(sign(page)).to_be_empty()

    box = figure(page).bounding_box()
    assert box and over_the_map
    seen = [hide_in(frame, over_the_map).crop(corners(box)) for frame in frames]
    # Each frame is the first one or the last one, and the change comes once.
    is_new = [not look_alike(frame, seen[0]) for frame in seen]
    assert [new for new, _ in groupby(is_new)] == [False, True]
    others = [frame for frame, new in zip(seen, is_new, strict=True) if new]
    assert all(look_alike(frame, seen[-1]) for frame in others)


def note_what_is_said(page: Page) -> None:
    """Note each text that comes in the status: a screen reader says each one."""
    page.evaluate("""() => {
        window.said = [];
        new MutationObserver((changes) => {
            for (const { addedNodes } of changes) {
                said.push(...[...addedNodes].map((node) => node.textContent));
            }
        }).observe(document.querySelector(".st-key-points_map [role=status]"),
                   {childList: true});
    }""")


def test_quick_changes_during_a_draw_end_on_the_last_with_no_old_picture(page, address):
    tiles = Tiles(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    page.evaluate(KEEP)
    tiles.keep_the_map_busy()
    note_what_is_said(page)

    choose(page, "Air")
    page.locator(COVERED).wait_for()
    expect(sign(page)).to_have_text("Loading the map")
    page.emulate_media(color_scheme="dark")
    choose(page, "Air and sabotage")
    choose(page, "Espionage")
    expect(sign(page)).to_have_css("color", colour_of("dark", "textColor"))
    wait_for_the_app(page)
    tiles.release()

    shows(page, ESPIONAGE | {"basemap": "land-dark-en"})
    expect(sign(page)).to_be_empty()
    assert page.evaluate("() => window.said") == ["Loading the map"]
    assert page.evaluate(SAME)


def test_a_drag_and_a_click_on_the_old_map_do_nothing_and_the_next_ones_work(
    page, address
):
    events = watch(page)
    tiles = Tiles(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    tiles.keep_the_map_busy()
    view = page.evaluate(VIEW)

    choose(page, "Air")
    page.locator(COVERED).wait_for()
    drag(page, 80, 60)
    entry = page.locator(".legend .traces").first.bounding_box()
    assert entry
    page.mouse.click(entry["x"] + 5, entry["y"] + 5)
    tiles.release()

    shows(page, AIR)
    assert page.evaluate(VIEW) == view
    move_the_map(page)
    click_entry(page, "Air")
    shows(page, AIR | {"points": {}, "hidden": ["Air"]})
    assert events == []


def note_times(page: Page) -> None:
    """Note in the page when the map gets its next data, and when the sign shows."""
    page.evaluate("""() => {
        window.times = {};
        const note = (role, name, options) => new MutationObserver(
            () => times[name] ??= performance.now()
        ).observe(document.querySelector(`.st-key-points_map [role=${role}]`), options);
        note("figure", "data", {attributeFilter: ["aria-label"]});
        note("status", "sign", {childList: true});
    }""")


def printed_maps(paper: bytes) -> list[Image.Image]:
    """The part of each printed page where the land of the map shows."""
    maps = []
    for sheet in pypdfium2.PdfDocument(paper):
        page = sheet.render(scale=2).to_pil().convert("RGB")
        other = ImageChops.difference(page, Image.new("RGB", page.size, LAND))
        land = other.convert("L").point(lambda value: 255 if value == 0 else 0)
        # The edge of a letter can have the colour of the land, but only for a few pixels.
        if box := land.filter(ImageFilter.MinFilter(9)).getbbox():
            maps.append(page.crop(box))
    return maps


def colours_of(picture: Image.Image, pixels: int = 1) -> set[Any]:
    """The colours that at least this number of pixels have."""
    colours = picture.getcolors(picture.width * picture.height) or []
    return {colour for count, colour in colours if count >= pixels}


def test_a_printed_page_shows_the_whole_map_and_leaves_no_picture_of_it(page, address):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    canvas = page.locator(".maplibregl-canvas")
    seen = Image.open(io.BytesIO(canvas.screenshot())).convert("RGB")

    # A browser can say twice that a print starts, for example after its preview.
    page.evaluate("() => window.dispatchEvent(new Event('beforeprint'))")
    # The app also sends the script of `print_charts.py`: it must leave the map alone.
    expect(page.locator(PRINT_CHARTS_LAYERS)).to_have_count(0)
    expect(page.locator(".st-key-points_map .main-svg[viewBox]")).to_have_count(0)
    # Chromium makes a page that is too wide up to two times smaller. A map that keeps its
    # size is still wider than this paper then.
    paper = page.pdf(print_background=True, width="300px", height="1000px")

    [printed] = printed_maps(paper)
    shape = seen.width / seen.height
    assert printed.width / printed.height == pytest.approx(shape, rel=0.03)
    # The first row of the screenshot can be the one above the map.
    land_and_discs = colours_of(seen.crop((0, 100, seen.width, 400)), pixels=100)
    assert len(land_and_discs) > 1
    assert land_and_discs <= colours_of(printed)
    expect(canvas).to_have_count(1)


def filter_with_no_mouse(page: Page) -> None:
    """Choose "Air" while the mouse, or the focus, stays on the map."""
    page.get_by_role("radio", name="Air", exact=True).evaluate("(node) => node.click()")


def test_a_drag_that_goes_on_when_the_data_change_ends_where_the_reader_leaves_it(
    page, address
):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    x, y = press(page)
    page.mouse.move(x + 50, y, steps=5)

    note_times(page)
    filter_with_no_mouse(page)
    page.wait_for_function("() => times.data")
    before = page.evaluate(VIEW)
    page.mouse.move(x + 100, y, steps=5)
    after = page.evaluate(VIEW)
    page.wait_for_timeout(300)  # a map that rests does not slide on
    page.mouse.up()

    shows(page, AIR)
    assert after != before
    assert page.evaluate(VIEW) == pytest.approx(after)
    assert events == []


def test_a_smaller_window_during_a_draw_takes_the_old_picture_away(page, address):
    tiles = Tiles(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    tiles.keep_the_map_busy()

    choose(page, "Air")
    page.locator(COVERED).wait_for()
    page.set_viewport_size({"width": 500, "height": 900})

    # Before the end of the longest wait, which takes the picture away too.
    expect(page.locator(COVERED)).to_have_count(0, timeout=2000)
    tiles.release()
    shows(page, AIR)


def names_in_the_map(page: Page) -> dict[str, list[str]]:
    """The names that a screen reader finds in the page: the figures and the buttons."""
    session = page.context.new_cdp_session(page)
    nodes = session.send("Accessibility.getFullAXTree")["nodes"]
    found: dict[str, list[str]] = {"figure": [], "button": []}
    for node in nodes:
        role = node.get("role", {}).get("value")
        if role in found and not node["ignored"]:
            found[role].append(node.get("name", {}).get("value", ""))
    return found


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_sign_of_loading_shows_after_a_second_to_each_reader(page, address, theme):
    page.emulate_media(color_scheme=theme)
    tiles = Tiles(page)
    page.goto(address)
    drawn = AIR_AND_SABOTAGE | {"basemap": f"land-{theme}-en"}
    shows(page, drawn)
    tiles.keep_the_map_busy()
    note_times(page)
    with_a_map = names_in_the_map(page)

    choose(page, "Air")
    expect(sign(page)).to_have_text("Loading the map")

    waited = page.evaluate("() => times.sign - times.data")
    assert 950 < waited < 3000
    expect(figure(page)).to_have_attribute("aria-busy", "true")
    expect(sign(page)).to_have_css("color", colour_of(theme, "textColor"))
    expect(sign(page)).to_have_css("background-color", background_of(theme))
    assert page.evaluate("() => document.activeElement.type") == "radio"
    assert with_a_map["figure"] == ["Map of the incidents"]
    assert "Reset view" in with_a_map["button"]
    during = names_in_the_map(page)
    assert during["figure"] == ["Map of the incidents"]
    assert "Reset view" not in during["button"]

    tiles.release()
    shows(page, AIR | {"basemap": f"land-{theme}-en"})
    expect(sign(page)).to_be_empty()
    assert names_in_the_map(page) == with_a_map


def test_the_focus_of_a_button_of_the_map_stays_after_a_draw(page, address):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    button(page, "Zoom in").focus()

    filter_with_no_mouse(page)

    shows(page, AIR)
    expect(button(page, "Zoom in")).to_be_focused()


NOTE_CONTEXTS = """() => {
    window.contexts = [];
    const { getContext } = HTMLCanvasElement.prototype;
    HTMLCanvasElement.prototype.getContext = function (...options) {
        const context = getContext.apply(this, options);
        if (options[0].startsWith("webgl") && !contexts.includes(context)) {
            contexts.push(context);
        }
        return context;
    };
}"""
"""Keep each WebGL context of the page: one for each map, live until the map is removed."""


@pytest.mark.parametrize(
    "held", [pytest.param(BASEMAPS, id="style"), pytest.param(Tiles.SLOW, id="tiles")]
)
def test_a_map_left_during_its_draw_is_removed_with_no_error(page, address, held):
    events = watch(page)
    page.add_init_script(f"({NOTE_CONTEXTS})()")
    tiles = Tiles(page)
    tiles.held = held
    with page.expect_request(held):
        page.goto(address)

    choose(page, "No incident")
    page.get_by_text("No incident at a place").wait_for()
    tiles.release()
    choose(page, "Air")

    shows(page, AIR)
    lost = page.evaluate("() => contexts.map((one) => one.isContextLost())")
    assert lost == [True] * (len(lost) - 1) + [False]
    # The browser stops the requests of the map that is removed.
    assert [event for event in events if "/tile/" not in event] == []


def test_the_map_comes_back_after_a_filter_with_no_point(page, address):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)

    choose(page, "No incident")
    page.get_by_text("No incident at a place").wait_for()
    expect(page.locator(".js-plotly-plot")).to_have_count(0)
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


def has_the_look_of(page: Page, theme: str) -> None:
    """Wait until the legend and the band around it have the colours of the theme."""
    legend = page.locator(".st-key-points_map .legendtext").first
    expect(legend).to_have_css("fill", colour_of(theme, "textColor"))
    band = page.locator(".st-key-points_map .main-svg").first
    expect(band).to_have_css("background-color", background_of(theme))


def canvas_box(page: Page) -> FloatRect:
    """The place and the size of the basemap in the window."""
    box = page.locator(".maplibregl-canvas").bounding_box()
    assert box
    return box


def fills_the_window(page: Page) -> None:
    """Wait until the map goes to the edges of the window, with its margin."""
    page.wait_for_function(
        f"""() => {{
            const box = {MAP}.getCanvas().getBoundingClientRect();
            const near = (gap) => gap >= 0 && gap < 20;
            return near(box.left) && near(innerWidth - box.right)
                && near(innerHeight - box.bottom) && box.top < 120;
        }}""",
        timeout=WAIT_MS,
    )


def is_back_in_the_page(
    page: Page, before: FloatRect, name: str = "Full screen"
) -> None:
    """Wait until the map has its former place and size, and its button the focus."""
    page.wait_for_function(
        f"""(before) => {{
            const box = {MAP}.getCanvas().getBoundingClientRect();
            return ["x", "y", "width", "height"].every((side) => box[side] === before[side]);
        }}""",
        arg=before,
        timeout=WAIT_MS,
    )
    expect(page.locator("dialog[open]")).to_have_count(0)
    expect(button(page, name)).to_be_focused()


@pytest.mark.parametrize("key", ["Escape", "Enter"])
def test_the_keyboard_opens_the_map_on_the_whole_window_and_closes_it(
    page, address, key
):
    events = watch(page)
    page.emulate_media(color_scheme="dark")
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE | {"basemap": "land-dark-en"})
    page.evaluate(KEEP)
    view = move_the_map(page)
    before = canvas_box(page)
    button(page, "Reset view").focus()

    page.keyboard.press("Tab")
    page.keyboard.press("Enter")

    fills_the_window(page)
    close = button(page, "Close full screen")
    expect(close).to_be_focused()
    expect(close).to_have_css("outline", f"1px solid {colour_of('dark', 'textColor')}")
    names = names_in_the_map(page)
    assert names["figure"] == ["Map of the incidents"]
    assert names["button"][-1] == "Close full screen"
    assert page.evaluate(VIEW) == view

    page.keyboard.press(key)

    is_back_in_the_page(page, before)
    assert (page.evaluate(SAME), page.evaluate(VIEW)) == (True, view)
    assert events == []


def test_the_map_fills_the_window_after_each_change_and_goes_back_to_its_size(
    page, address
):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    view = move_the_map(page)
    before = canvas_box(page)
    button(page, "Full screen").click()
    fills_the_window(page)

    # The page behind gets no mouse: these are changes of a run that was not at its end.
    filter_with_no_mouse(page)
    shows(page, AIR)
    fills_the_window(page)
    page.set_viewport_size({"width": 700, "height": 500})
    fills_the_window(page)
    page.emulate_media(color_scheme="dark")
    has_the_look_of(page, "dark")
    expect(page.locator("dialog")).to_have_css(
        "background-color", background_of("dark")
    )
    page.get_by_role("radio", name="fr", exact=True).evaluate("(node) => node.click()")
    shows(page, AIR | {"basemap": "land-dark-fr"})
    fills_the_window(page)
    assert page.evaluate(VIEW) == view

    page.set_viewport_size({"width": 1280, "height": 900})
    button(page, "Fermer le plein écran").click()

    is_back_in_the_page(page, before, "Plein écran")
    assert page.evaluate(VIEW) == view
    assert events == []


def test_the_old_picture_and_the_text_of_a_failure_are_right_on_the_whole_window(
    page, address
):
    tiles = Tiles(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    before = canvas_box(page)
    tiles.keep_the_map_busy()
    button(page, "Full screen").click()

    filter_with_no_mouse(page)
    expect(sign(page)).to_have_text("Loading the map")
    cover = page.locator(COVERED).locator("xpath=preceding-sibling::*[1]")
    assert cover.bounding_box() == page.locator(COVERED).bounding_box()
    over_the_map = sign(page).bounding_box()
    assert over_the_map
    middle = over_the_map["x"] + over_the_map["width"] / 2
    assert middle == pytest.approx(1280 / 2, abs=1)

    page.keyboard.press("Escape")
    expect(page.locator(COVERED)).to_have_count(0, timeout=2000)
    tiles.release()
    shows(page, AIR)
    is_back_in_the_page(page, before)

    button(page, "Full screen").click()
    page.route(BASEMAPS, lambda route: route.abort())
    page.get_by_role("radio", name="fr", exact=True).evaluate("(node) => node.click()")
    expect(page.get_by_text("The map cannot be shown.")).to_be_visible()
    expect(page.locator("dialog")).to_be_hidden()
    choose(page, "en")
    expect(page.locator(".maplibregl-canvas")).to_be_visible()
    shows(page, AIR)
    assert canvas_box(page) == before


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
    has_the_look_of(page, "dark")
    choose(page, "Air")
    shows(page, AIR | {"basemap": "land-dark-fr"})
    has_the_look_of(page, "dark")
    assert page.evaluate(VIEW) == view

    page.emulate_media(color_scheme="light")
    has_the_look_of(page, "light")
    choose(page, "en")
    shows(page, AIR)
    has_the_look_of(page, "light")
    assert page.evaluate(VIEW) == view
    expect(button(page, "Reset view")).to_have_count(1)
    assert events == []


def test_a_page_that_names_no_color_scheme_has_the_theme_of_the_run(page, address):
    events = watch(page)
    page.emulate_media(color_scheme="dark")
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE | {"basemap": "land-dark-en"})

    page.add_style_tag(content="* { color-scheme: normal !important }")
    choose(page, "Air")

    shows(page, AIR | {"basemap": "land-dark-en"})
    has_the_look_of(page, "dark")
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
    page.route(BASEMAPS, style_with_tiles)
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


def test_a_page_left_open_takes_the_plotly_file_of_a_new_release(page, address):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    page.evaluate(KEEP)
    view = move_the_map(page)

    note_times(page)
    page.get_by_text("New release", exact=True).click()

    page.wait_for_function("() => times.data")
    shows(page, AIR_AND_SABOTAGE)
    assert not page.evaluate(SAME)
    assert page.evaluate(VIEW) == view
    assert events == []


def test_a_map_that_cannot_follow_gives_way_to_the_text_and_comes_back(page, address):
    tiles = Tiles(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    view = move_the_map(page)
    page.route(BASEMAPS, lambda route: route.abort())

    choose(page, "fr")
    expect(page.get_by_text("The map cannot be shown.")).to_be_visible()
    expect(page.locator(".maplibregl-canvas")).to_be_hidden()
    page.unroute(BASEMAPS)
    tiles.held = Tiles.SLOW
    with page.expect_request(f"{HOST}/tile/**"):
        choose(page, "Air")
    expect(page.locator(".maplibregl-canvas")).to_be_hidden()
    tiles.release()

    shows(page, AIR | {"basemap": "land-light-fr"})
    expect(page.locator(".maplibregl-canvas")).to_be_visible()
    assert page.evaluate(VIEW) == view


def test_the_label_of_a_point_shows_html_as_text_and_goes_at_a_redraw(page, address):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)

    hover = hover_at(page, (0.0, 50.0))

    assert "<img src=x" in hover
    assert page.locator(".st-key-points_map img").count() == 0
    assert page.title() != "ran"

    page.mouse.move(0, 0)  # in one jump, after which the label stays
    choose(page, "Air")
    shows(page, AIR)
    expect(page.locator(".st-key-points_map .hovertext")).to_have_count(0)


START = [2.7, 14, 53, 0, 0]
"""The start view, as `VIEW` gives it."""

ROOM = f"""([west, south, east, north]) => {{
    const map = {MAP};
    const edge = map.getContainer().getBoundingClientRect();
    const credit = document.querySelector('.maplibregl-ctrl-attrib')
        .getBoundingClientRect();
    const bottom = credit.height ? credit.top - edge.top : edge.height;
    const corners = [[west, south], [west, north], [east, south], [east, north]]
        .map((place) => map.project(place));
    const [xs, ys] = [corners.map((c) => c.x), corners.map((c) => c.y)];
    return [Math.min(...xs), Math.min(...ys),
            edge.width - Math.max(...xs), bottom - Math.max(...ys)];
}}"""
"""The pixels between a box and the left, the top, the right and the credit of the map, or
its bottom when it has no credit. A number under 0 is a part that the reader cannot see."""


def away(state: dict) -> dict:
    """The parts of a state that do not depend on the place that the map shows."""
    return {part: value for part, value in state.items() if part != "points"}


def in_view(page: Page, *codes: str) -> bool:
    """True when the map shows the whole box of each country."""
    return all(min(page.evaluate(ROOM, countries_box([code]))) >= 0 for code in codes)


def click_country(page: Page, code: str) -> None:
    """Pick a country of the small app, or take it away, with no use of the mouse."""
    country = page.get_by_test_id("stButtonGroup").locator("button", has_text=code)
    country.evaluate("(node) => node.click()")


def pick(page: Page, code: str) -> list[float]:
    """Pick a country, or take it away, and return the view when the map has moved."""
    before = page.evaluate(VIEW)
    click_country(page, code)
    page.wait_for_function(
        f"""(before) => ({DRAWN})() !== null
            && JSON.stringify(({VIEW})()) !== JSON.stringify(before)""",
        arg=before,
        timeout=WAIT_MS,
    )
    return page.evaluate(VIEW)


def test_the_map_goes_to_the_picked_countries_and_back_to_the_start_view(page, address):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    page.evaluate(KEEP)
    move_the_map(page)

    zoom, *_, bearing, pitch = pick(page, "CY")
    assert (zoom, bearing, pitch) == (7, 0, 0)
    assert in_view(page, "CY")

    move_the_map(page)
    pick(page, "PT")
    assert in_view(page, "CY", "PT")

    pick(page, "CY")
    assert in_view(page, "PT")
    assert pick(page, "PT") == START
    assert page.evaluate(SAME)
    assert events == []


def zoom_in(page: Page) -> None:
    """Use a button of the map: plotly.js then keeps the next moves in another way."""
    page.locator(".maplibregl-canvas").hover()
    button(page, "Zoom in").click()
    page.wait_for_function(f"() => {MAP}.getZoom() > 2.7 && !{MAP}.isMoving()")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param(None, None, id="reader-moved-nothing"),
        pytest.param(zoom_in, None, id="reader-used-a-button-before"),
        pytest.param(None, move_the_map, id="reader-moved-the-map-after"),
    ],
)
def test_each_other_change_leaves_the_map_where_it_is_with_countries_picked(
    page,
    address,
    before: Callable[[Page], object] | None,
    after: Callable[[Page], object] | None,
):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    if before:
        before(page)
    pick(page, "CY")
    pick(page, "PT")
    if after:
        after(page)
    view = page.evaluate(VIEW)

    choose(page, "Air")
    shows(page, away(AIR))
    assert page.evaluate(VIEW) == view
    toggle_cells(page)
    shows(page, away(AIR | {"cells": True}))
    assert page.evaluate(VIEW) == view
    page.emulate_media(color_scheme="dark")
    toggle_cells(page)
    shows(page, away(AIR | {"basemap": "land-dark-en"}))
    assert page.evaluate(VIEW) == view
    choose(page, "fr")  # The app then gives the countries in another order.
    shows(page, away(AIR | {"basemap": "land-dark-fr"}))
    assert page.evaluate(VIEW) == view


def test_a_link_opens_the_map_on_its_country_and_the_reset_button_shows_the_start_view(
    page, address
):
    events = watch(page)
    page.goto(f"{address}/?countries=MT")
    shows(page, away(AIR_AND_SABOTAGE))
    assert page.evaluate(VIEW)[0] == 7
    assert in_view(page, "MT")

    page.locator(".maplibregl-canvas").hover()
    button(page, "Reset view").click()
    page.wait_for_function(
        f"(start) => JSON.stringify(({VIEW})()) === JSON.stringify(start)", arg=START
    )
    choose(page, "Air")
    shows(page, AIR)
    assert page.evaluate(VIEW) == START
    assert events == []


def test_a_country_with_no_box_does_not_change_the_place_of_the_map(page, address):
    events = watch(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    cyprus = pick(page, "CY")
    move_the_map(page)

    assert pick(page, "UA") == pytest.approx(cyprus)
    assert pick(page, "CY") == START
    assert events == []


def style_with_a_credit(route: Route) -> None:
    """Answer a style file with a credit of two lines on a phone, as the real one."""
    style = named_style(basemap_of(route.request.url))
    style["sources"]["unused"]["attribution"] = (
        "OpenFreeMap © OpenMapTiles Data from OpenStreetMap, and the shapes of the land"
    )
    layer = {"id": "credit", "type": "fill", "source": "unused"}
    style["layers"].append(layer)
    route.fulfill(json=style)


def test_on_a_phone_the_credit_and_a_long_legend_cover_no_part_of_a_picked_country(
    page, address
):
    page.route(BASEMAPS, style_with_a_credit)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    height = canvas_box(page)["height"]
    credit = page.locator(".maplibregl-ctrl-attrib").bounding_box()
    assert credit and credit["height"] > 40
    assert not in_view(page, "CY")

    pick(page, "CY")
    assert in_view(page, "CY")

    choose(page, "No incident")
    page.get_by_text("No incident at a place").wait_for()
    click_country(page, "CY")
    click_country(page, "PT")
    choose(page, "Five domains")
    shows(
        page,
        {"legend": ["Air", "Sabotage", "Maritime", "Information", "Espionage"]},
    )
    assert canvas_box(page)["height"] < height
    assert in_view(page, "PT")


def test_a_country_picked_during_a_draw_moves_the_map_after_one_more_change(
    page, address
):
    tiles = Tiles(page)
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    tiles.keep_the_map_busy()

    choose(page, "Air")
    page.locator(COVERED).wait_for()
    click_country(page, "CY")
    wait_for_the_app(page)
    choose(page, "Espionage")
    wait_for_the_app(page)
    tiles.release()

    shows(page, away(ESPIONAGE))
    assert page.evaluate(VIEW)[0] == 7
    assert in_view(page, "CY")


def test_a_country_picked_on_the_whole_window_fits_it_and_stays_after(page, address):
    page.goto(address)
    shows(page, AIR_AND_SABOTAGE)
    before = canvas_box(page)
    button(page, "Full screen").click()
    fills_the_window(page)

    view = pick(page, "PT")
    fills_the_window(page)
    assert in_view(page, "PT")
    # Nearer than the height of the map in the page allows.
    assert view[0] > 5.8

    page.keyboard.press("Escape")
    is_back_in_the_page(page, before)
    assert page.evaluate(VIEW) == view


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
            const points = (plot._fullData ?? []).reduce(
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

        # Streamlit keeps the card on one printed page because of a class of the script.
        page.emulate_media(media="print")
        cards = page.get_by_test_id("stVerticalBlock").filter(
            has=page.locator(".st-key-points_map")
        )
        expect(cards.last).to_have_css("break-inside", "avoid")


def test_the_geography_page_opens_its_map_on_the_country_of_a_link(open_page):
    plain = "Map of the incidents at a place, coloured by domain"
    with open_page("map", "lang=en&countries=DE", name="points-map-country") as page:
        first = shown_with(page, plain)
        assert page.evaluate(VIEW)[0] > 4
        assert in_view(page, "DE")

        sidebar = page.get_by_test_id("stSidebar")
        sidebar.get_by_role("button", name="Reset filters").click()
        page.locator("h3", has_text=f"{first} incidents at a place").wait_for(
            state="hidden"
        )
        assert shown_with(page, plain) > first
        page.wait_for_function(
            f"(start) => JSON.stringify(({VIEW})()) === JSON.stringify(start)",
            arg=START,
        )
