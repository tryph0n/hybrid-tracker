"""The static front page draws its page and its charts in the stored theme choice, else in the theme of the browser setting."""

import http.server
import re
import shutil
import threading
from collections.abc import Iterator
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pandas as pd
import pytest
from axe_playwright_python.sync_playwright import Axe
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from checks import axe_faults, button_bar_faults
from playwright.sync_api import Browser, Page, Playwright, Route, expect
from touch import swipe_up

from tracker.addresses import DASHBOARD_URL, SITE_URL
from tracker.display import hub, i18n, site
from tracker.display.design import theme_colours
from tracker.display.pages import THEME_KEY
from tracker.schema import read_csv
from tracker.sources import SOURCES

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "tests" / "fixtures" / "events"
SETTLE_MS = 20_000
"""The longest wait for a chart to be drawn or redrawn."""
SIZE_TOLERANCE_PX = 2
"""The difference allowed between the width of a drawn chart and that of its element."""

READ_CHARTS = """() => Object.fromEntries(['timeline', 'points-map'].map((id) => {
    const div = document.getElementById(id);
    const full = div && div._fullLayout;
    return [id, full ? {
        paper: full.paper_bgcolor,
        width: full.width,
        element: div.clientWidth,
        style: full.map ? full.map.style : null,
        maps: div.querySelectorAll('.maplibregl-map').length,
    } : null];
}))"""
"""Read the drawn state of each chart of the page."""


MAP_DRAWN = """() => {
    const map = document.getElementById('points-map')._fullLayout.map._subplot.map;
    return map.isStyleLoaded() && !map.isMoving()
        && map.getStyle().layers.some((layer) => layer.id.startsWith('plotly-trace-layer'));
}"""
"""True when the map of the page, as it is now, has loaded its style and holds the layers of its event points. It is the drawn map only once the draws have settled (`DRAWS_SETTLED`): while a new style loads, the old map still passes. A new draw while the map loads its style leaves it with no such layer and makes it report an error later."""

DRAWS_SETTLED = """() => Promise.allSettled(
    [...document.querySelectorAll('[data-figures]')].map((div) => div.drawing))
    .then((results) => results.filter((result) => result.status === 'rejected')
        .map((result) => String(result.reason)))"""
"""Wait for the last draw of each chart to settle, and give the errors of the draws that failed."""

LOG_DRAWS = """() => {
    window.draws = [];
    const react = Plotly.react;
    Plotly.react = (div, ...args) => {
        window.draws.push(div.id + ' start');
        return react(div, ...args).finally(() => window.draws.push(div.id + ' end'));
    };
}"""
"""A script for the open page that logs when each redraw of a chart starts and settles."""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """A file handler that writes no line to the log for each request.

    With the query `cut`, it sends a page up to the end of its first `<option>`, and the
    rest only when a test sets `send_rest`, as a slow network can do.
    """

    send_rest = threading.Event()

    def do_GET(self) -> None:
        """Send the file, in two parts with the query `cut`."""
        address = urlsplit(self.path)
        if address.query != "cut":
            super().do_GET()
            return
        page = Path(self.translate_path(address.path), "index.html").read_bytes()
        first, mark, rest = page.partition(b"</option>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(first + mark)
        self.send_rest.wait(SETTLE_MS / 1000)
        self.wfile.write(rest)

    def log_message(self, format: str, *args: object) -> None:
        """Write nothing."""


def compile_french(target: Path) -> None:
    """Compile the committed French catalogue into `target`, as `pybabel compile` does."""
    po_file = i18n.LOCALES / "fr" / "LC_MESSAGES" / "messages.po"
    with po_file.open("rb") as file:
        catalog = read_po(file)
    folder = target / "fr" / "LC_MESSAGES"
    folder.mkdir(parents=True)
    with (folder / "messages.mo").open("wb") as file:
        write_mo(file, catalog)
    shutil.copy(i18n.LOCALES / "messages.pot", target)


@pytest.fixture(scope="module")
def site_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Build the site from the sample events and serve it on a local port."""
    locales = tmp_path_factory.mktemp("locales")
    compile_french(locales)
    patch = pytest.MonkeyPatch()
    patch.setattr(i18n, "LOCALES", locales)
    events = pd.concat(
        [
            read_csv(SAMPLES / f"{name}.csv")
            for name, source in SOURCES.items()
            if source.table == "events" and source.family == "open"
        ],
        ignore_index=True,
    )
    out = tmp_path_factory.mktemp("site")
    site.build_site(
        hub.Published(events, "0" * 40, "2026-11-26", from_snapshot=False), out
    )
    patch.undo()
    handler = partial(QuietHandler, directory=str(out))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def serve_static_locally(page: Page, site_url: str) -> None:
    """Send the requests for the static files of the live site to the local site."""

    def to_local(route: Route) -> None:
        local = page.request.get(route.request.url.replace(SITE_URL, f"{site_url}/"))
        route.fulfill(
            response=local,
            headers={**local.headers, "access-control-allow-origin": "*"},
        )

    page.route(re.compile(re.escape(SITE_URL) + r"static/.*"), to_local)


BLOCKED_STORAGE = """Object.defineProperty(window, 'localStorage', {
    get() { throw new DOMException('blocked', 'SecurityError'); },
})"""
"""An init script for a browser that lets a page neither read nor write its local storage."""

BODY_BACKGROUND = """new MutationObserver((records, observer) => {
    if (document.body) {
        window.bodyBackground = getComputedStyle(document.body).backgroundColor;
        observer.disconnect();
    }
}).observe(document, {childList: true, subtree: true})"""
"""An init script that keeps the background of the page at the moment its `<body>` element is added."""


CONTROL = "#theme-choice"
"""The selector of the control of the theme in the band."""

CONTROL_VALUE = f"() => document.querySelector('{CONTROL}').value"
"""Read the value that the control shows."""

STORED_CHOICE = f"() => localStorage.getItem({THEME_KEY!r})"
"""Read the stored theme choice."""


TILES = "https://tiles.openfreemap.org/**"
"""The address of the tiles, the glyphs and the sprites of the map."""


def release_tiles(page: Page, held_tiles: list[Route]) -> None:
    """Answer the held requests for the tiles, and hold no other one."""
    page.unroute(TILES)
    for route in held_tiles:
        route.continue_()


def open_site(
    browser: Browser,
    site_url: str,
    scheme: str,
    *,
    block_theme_script: bool = False,
    held: list[Route] | None = None,
    held_tiles: list[Route] | None = None,
    stored: str | None = None,
    init_scripts: tuple[str, ...] = (),
    errors: list[str] | None = None,
    path: str = "en/",
    context_args: dict[str, Any] | None = None,
) -> Page:
    """Open a page of the site in a browser of this colour scheme, by default the English front page.

    The map reads its style from the address of the live site, which has no dark
    style yet, so that address goes to the local site. A blocked theme script
    leaves the page with the light figures.

    Args:
        browser: The browser.
        site_url: The address of the local site.
        scheme: The colour scheme of the browser, `light` or `dark`.
        block_theme_script: Refuse the request for the theme script.
        held: A list that receives the request for the chart library, which is then neither answered nor refused until the test calls `continue_` on it. The call returns when the page starts, not when it has loaded.
        held_tiles: A list that receives the requests for the tiles of the map, which wait until the test calls `release_tiles`.
        stored: A value to put in the theme key of the local storage before the page loads.
        init_scripts: Scripts that run in the page before its own scripts.
        errors: A list that receives the script errors of the page.
        path: The path of the page in the site.
        context_args: The arguments of the browser context, by default a desktop window.
    """
    context = browser.new_context(
        color_scheme=scheme,
        **(context_args or {"viewport": {"width": 1280, "height": 900}}),
    )
    page = context.new_page()
    if errors is not None:
        page.on("pageerror", lambda error: errors.append(str(error)))
    if stored is not None:
        page.add_init_script(f"window.localStorage.setItem({THEME_KEY!r}, {stored!r})")
    for script in init_scripts:
        page.add_init_script(script)

    serve_static_locally(page, site_url)
    if block_theme_script:
        page.route("**/theme.js", lambda route: route.abort())
    if held is not None:
        page.route("**/plotly.min.js", held.append)
    if held_tiles is not None:
        page.route(TILES, held_tiles.append)
    page.goto(f"{site_url}/{path}", wait_until="commit" if held is not None else "load")
    return page


def page_background(page: Page) -> str:
    """The background colour of the page, as the browser computes it."""
    return str(page.evaluate("() => getComputedStyle(document.body).backgroundColor"))


def css_rgb(colour: str) -> str:
    """A `#rrggbb` colour as the `rgb(r, g, b)` text that the browser computes."""
    red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgb({red}, {green}, {blue})"


def wait_for_charts(page: Page, background: str, style_name: str) -> dict[str, dict]:
    """Wait until both charts are drawn on this background with this map style, the last draw of each chart has settled with no error, and the map holds its points; return them."""
    page.wait_for_function(
        """([colour, name]) => {
            const read = (id) => document.getElementById(id) && document.getElementById(id)._fullLayout;
            const timeline = read('timeline');
            const map = read('points-map');
            return timeline && map && timeline.paper_bgcolor === colour
                && map.paper_bgcolor === colour && String(map.map.style).includes(name);
        }""",
        arg=[background, style_name],
        timeout=SETTLE_MS,
    )
    failed = page.wait_for_function(DRAWS_SETTLED, timeout=SETTLE_MS).json_value()
    assert failed == []
    page.wait_for_function(MAP_DRAWN, timeout=SETTLE_MS)
    return page.evaluate(READ_CHARTS)


@pytest.mark.parametrize(
    ("scheme", "stored", "shown"),
    [
        ("dark", None, "dark"),
        ("light", None, "light"),
        ("dark", "light", "light"),
        ("light", "dark", "dark"),
        ("dark", "sepia", "dark"),
        ("light", "sepia", "light"),
    ],
    ids=[
        "no-choice-dark-system",
        "no-choice-light-system",
        "light-chosen-dark-system",
        "dark-chosen-light-system",
        "unknown-value-dark-system",
        "unknown-value-light-system",
    ],
)
def test_the_page_and_both_charts_are_in_the_stored_theme_else_the_system_one_and_one_map_is_drawn(
    browser, site_url, scheme, stored, shown
):
    errors: list[str] = []
    page = open_site(browser, site_url, scheme, stored=stored, errors=errors)
    colour = theme_colours(shown == "dark").page

    charts = wait_for_charts(page, colour, f"basemap-{shown}-en-")

    assert page_background(page) == css_rgb(colour)
    assert page.evaluate("() => typeof window.data") == "undefined"
    assert charts["points-map"]["maps"] == 1
    assert errors == []
    page.context.close()


def test_a_stored_dark_choice_gives_the_dark_colours_when_the_body_element_is_added(
    browser, site_url
):
    page = open_site(
        browser, site_url, "light", stored="dark", init_scripts=(BODY_BACKGROUND,)
    )
    wait_for_charts(page, theme_colours(True).page, "basemap-dark-en-")

    assert page.evaluate("() => window.bodyBackground") == css_rgb(
        theme_colours(True).page
    )
    page.context.close()


@pytest.mark.parametrize(
    ("stored", "other"),
    [("light", "dark"), ("dark", "light")],
    ids=["light-chosen", "dark-chosen"],
)
def test_with_a_stored_choice_a_change_of_the_setting_changes_neither_the_page_nor_the_charts(
    browser, site_url, stored, other
):
    page = open_site(browser, site_url, stored, stored=stored)
    colour = theme_colours(stored == "dark").page
    before = wait_for_charts(page, colour, f"basemap-{stored}-en-")
    page.evaluate(
        """() => {
            window.changed = false;
            matchMedia('(prefers-color-scheme: dark)').addEventListener(
                'change', () => { window.changed = true; });
        }"""
    )

    page.emulate_media(color_scheme=other)
    page.wait_for_function("() => window.changed")

    assert page_background(page) == css_rgb(colour)
    assert page.evaluate(READ_CHARTS) == before
    page.context.close()


CHOOSE_AT_SECOND_CHART = """new MutationObserver((records, observer) => {
    if (document.querySelectorAll('[data-figures]').length === 2) {
        window.chooseTheme('NAME');
        observer.disconnect();
    }
}).observe(document, {childList: true, subtree: true})"""
"""An init script that makes the choice NAME when the element of the second chart is added, between the scripts of the two charts."""


LIBRARY_HELD_TEXT = """() => {
    const visible = (selector) => [...document.querySelectorAll(selector)]
        .filter((element) => element.getBoundingClientRect().height > 0).length;
    return {
        library: typeof Plotly,
        lead: visible('main > p'),
        figures: visible('.figures li'),
        latest: visible('.latest li'),
    };
}"""
"""Count what the visitor can see of the text, the figures and the latest incidents, and say whether the chart library is there."""


def hold_the_library(browser, site_url, scheme, held, errors):
    """Open the front page with the request for the chart library held, and wait until the latest incidents are in the page."""
    page = open_site(browser, site_url, scheme, held=held, errors=errors)
    page.wait_for_selector(".latest li:nth-child(5)", timeout=SETTLE_MS)
    assert len(held) == 1
    return page


def test_the_text_the_figures_and_the_latest_incidents_show_while_the_chart_library_is_held_and_both_charts_are_drawn_when_it_arrives(
    browser, site_url
):
    errors: list[str] = []
    held: list[Route] = []
    page = hold_the_library(browser, site_url, "light", held, errors)

    seen = page.evaluate(LIBRARY_HELD_TEXT)

    assert seen["library"] == "undefined"
    assert seen["lead"] >= 1
    assert (seen["figures"], seen["latest"]) == (4, 5)
    held[0].continue_()
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    assert errors == []
    page.context.close()


def test_the_control_shows_the_stored_choice_while_the_chart_library_is_held_and_the_keyboard_can_choose_system_then(
    browser, site_url
):
    errors: list[str] = []
    held: list[Route] = []
    page = open_site(
        browser, site_url, "light", held=held, stored="dark", errors=errors
    )
    page.wait_for_selector(".latest li:nth-child(5)", timeout=SETTLE_MS)
    assert len(held) == 1
    assert page_background(page) == css_rgb(theme_colours(True).page)
    page.wait_for_function(
        f"() => document.querySelector('{CONTROL}').value === 'dark'"
    )

    choose_with_the_keyboard(page, "s")

    page.wait_for_function(
        f"() => localStorage.getItem({THEME_KEY!r}) === null", timeout=SETTLE_MS
    )
    assert page.evaluate(CONTROL_VALUE) == "system"
    assert page_background(page) == css_rgb(theme_colours(False).page)
    held[0].continue_()
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    assert page.evaluate(CONTROL_VALUE) == "system"
    assert page.evaluate(STORED_CHOICE) is None
    assert errors == []
    page.context.close()


def test_the_control_shows_the_stored_choice_when_the_page_arrives_in_two_parts_cut_inside_its_list(
    browser, site_url
):
    held: list[Route] = []
    page = open_site(
        browser, site_url, "light", held=held, stored="dark", path="en/?cut"
    )
    page.wait_for_function(
        f"() => document.querySelectorAll('{CONTROL} option').length === 1"
    )

    QuietHandler.send_rest.set()

    page.wait_for_selector(".latest li:nth-child(5)", timeout=SETTLE_MS)
    assert len(held) == 1
    assert page.evaluate(CONTROL_VALUE) == "dark"
    page.context.close()


def test_a_choice_made_with_the_control_while_the_chart_library_is_held_applies_at_once_and_both_charts_the_control_and_the_stored_choice_follow(
    browser, site_url
):
    errors: list[str] = []
    held: list[Route] = []
    page = hold_the_library(browser, site_url, "light", held, errors)
    dark = theme_colours(True).page

    page.select_option(CONTROL, "dark")

    page.wait_for_function(
        "(colour) => getComputedStyle(document.body).backgroundColor === colour",
        arg=css_rgb(dark),
    )
    assert page.evaluate(STORED_CHOICE) == "dark"
    held[0].continue_()
    charts = wait_for_charts(page, dark, "basemap-dark-en-")
    assert page_background(page) == css_rgb(dark)
    assert page.evaluate(CONTROL_VALUE) == "dark"
    assert page.evaluate(
        "() => getComputedStyle(document.querySelector('.theme-control label')).color"
    ) == css_rgb(theme_colours(True).text)
    assert page.evaluate(STORED_CHOICE) == "dark"
    assert charts["timeline"]["paper"] == dark
    assert charts["points-map"]["maps"] == 1
    assert errors == []
    page.context.close()


@pytest.mark.parametrize(
    ("scheme", "chosen"),
    [("dark", "light"), ("light", "dark")],
    ids=["light-chosen-on-dark-system", "dark-chosen-on-light-system"],
)
def test_a_choice_made_while_the_page_loads_leaves_both_charts_drawn_in_it_with_the_points(
    browser, site_url, scheme, chosen
):
    errors: list[str] = []
    page = open_site(
        browser,
        site_url,
        scheme,
        init_scripts=(CHOOSE_AT_SECOND_CHART.replace("NAME", chosen),),
        errors=errors,
    )
    colour = theme_colours(chosen == "dark").page

    charts = wait_for_charts(page, colour, f"basemap-{chosen}-en-")

    assert charts["timeline"]["paper"] == colour
    assert charts["points-map"]["maps"] == 1
    assert errors == []
    page.context.close()


def test_two_choices_in_a_short_time_draw_the_map_one_draw_at_a_time_and_end_in_the_last_one(
    browser, site_url
):
    errors: list[str] = []
    page = open_site(browser, site_url, "light", errors=errors)
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    page.evaluate(LOG_DRAWS)

    page.evaluate(
        "() => { chooseTheme('dark'); setTimeout(() => chooseTheme('light'), 50); }"
    )
    page.wait_for_function(
        "() => window.draws.filter((step) => step.startsWith('points-map')).length === 4",
        timeout=SETTLE_MS,
    )

    light = theme_colours(False).page
    charts = wait_for_charts(page, light, "basemap-light-en-")
    draws = page.evaluate(
        "() => window.draws.filter((s) => s.startsWith('points-map'))"
    )
    assert draws == [
        "points-map start",
        "points-map end",
        "points-map start",
        "points-map end",
    ]
    assert page_background(page) == css_rgb(light)
    assert charts["points-map"]["maps"] == 1
    assert errors == []
    page.context.close()


def test_a_choice_that_keeps_the_shown_theme_does_not_draw_the_charts_again(
    browser, site_url
):
    page = open_site(browser, site_url, "light")
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    page.evaluate(
        """() => {
            window.redraws = 0;
            const react = Plotly.react;
            Plotly.react = (...args) => { window.redraws += 1; return react(...args); };
        }"""
    )

    page.evaluate("() => { chooseTheme('light'); chooseTheme('system'); }")
    page.wait_for_function(DRAWS_SETTLED, timeout=SETTLE_MS)
    assert page.evaluate("() => window.redraws") == 0

    page.evaluate("() => chooseTheme('dark')")
    wait_for_charts(page, theme_colours(True).page, "basemap-dark-en-")
    assert page.evaluate("() => window.redraws") == 2
    page.context.close()


def test_the_entry_of_the_theme_script_redraws_the_page_and_both_charts_keeps_the_choice_and_system_removes_it(
    browser, site_url
):
    errors: list[str] = []
    page = open_site(browser, site_url, "light", errors=errors)
    dark = theme_colours(True).page
    light = theme_colours(False).page
    wait_for_charts(page, light, "basemap-light-en-")
    page.evaluate("() => { window.sameDocument = true; }")

    page.evaluate("() => chooseTheme('dark')")
    charts = wait_for_charts(page, dark, "basemap-dark-en-")
    assert page_background(page) == css_rgb(dark)
    assert page.evaluate(STORED_CHOICE) == "dark"
    assert charts["points-map"]["maps"] == 1
    for chart in charts.values():
        assert abs(chart["width"] - chart["element"]) <= SIZE_TOLERANCE_PX

    page.evaluate("() => chooseTheme('light')")
    charts = wait_for_charts(page, light, "basemap-light-en-")
    assert page_background(page) == css_rgb(light)
    assert page.evaluate(STORED_CHOICE) == "light"
    assert charts["points-map"]["maps"] == 1
    for chart in charts.values():
        assert abs(chart["width"] - chart["element"]) <= SIZE_TOLERANCE_PX

    page.emulate_media(color_scheme="dark")
    page.evaluate("() => chooseTheme('system')")
    wait_for_charts(page, dark, "basemap-dark-en-")
    assert page_background(page) == css_rgb(dark)
    assert page.evaluate(STORED_CHOICE) is None

    page.emulate_media(color_scheme="light")
    wait_for_charts(page, light, "basemap-light-en-")
    assert page_background(page) == css_rgb(light)
    assert page.evaluate("() => window.sameDocument") is True
    assert errors == []
    page.context.close()


def test_a_page_restored_from_the_cache_applies_the_choice_stored_since_and_shows_it_in_the_control(
    browser, site_url
):
    errors: list[str] = []
    page = open_site(browser, site_url, "light", errors=errors)
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    assert page.evaluate(CONTROL_VALUE) == "system"

    page.evaluate(f"() => localStorage.setItem({THEME_KEY!r}, 'dark')")
    page.evaluate(
        "() => window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"
    )

    dark = theme_colours(True).page
    wait_for_charts(page, dark, "basemap-dark-en-")
    assert page_background(page) == css_rgb(dark)
    assert page.evaluate(CONTROL_VALUE) == "dark"
    assert errors == []
    page.context.close()


def test_with_a_storage_that_throws_the_page_follows_the_system_and_the_entry_changes_the_open_page(
    browser, site_url
):
    errors: list[str] = []
    page = open_site(
        browser, site_url, "dark", init_scripts=(BLOCKED_STORAGE,), errors=errors
    )
    dark = theme_colours(True).page
    light = theme_colours(False).page
    wait_for_charts(page, dark, "basemap-dark-en-")
    assert page_background(page) == css_rgb(dark)

    page.evaluate("() => chooseTheme('light')")

    wait_for_charts(page, light, "basemap-light-en-")
    assert page_background(page) == css_rgb(light)
    assert errors == []
    page.context.close()


def test_a_change_of_the_setting_while_the_page_is_open_redraws_both_charts_with_no_reload(
    browser, site_url
):
    page = open_site(browser, site_url, "dark")
    dark = theme_colours(True).page
    light = theme_colours(False).page
    wait_for_charts(page, dark, "basemap-dark-en-")
    page.evaluate("() => { window.sameDocument = true; }")

    page.emulate_media(color_scheme="light")
    charts = wait_for_charts(page, light, "basemap-light-en-")

    assert page.evaluate("() => window.sameDocument") is True
    assert page_background(page) == css_rgb(light)
    assert charts["points-map"]["maps"] == 1
    for chart in charts.values():
        assert abs(chart["width"] - chart["element"]) <= SIZE_TOLERANCE_PX

    page.emulate_media(color_scheme="dark")
    charts = wait_for_charts(page, dark, "basemap-dark-en-")
    assert page_background(page) == css_rgb(dark)
    page.context.close()


def test_with_the_theme_script_blocked_the_page_follows_the_system_and_the_charts_are_light(
    browser, site_url
):
    page = open_site(browser, site_url, "dark", block_theme_script=True)
    light = theme_colours(False).page

    charts = wait_for_charts(page, light, "basemap-light-en-")

    assert charts["timeline"]["paper"] == light
    assert charts["points-map"]["maps"] == 1
    assert page_background(page) == css_rgb(theme_colours(True).page)
    assert page.locator(CONTROL).is_visible() is False
    assert page.locator("nav.languages").is_visible() is True
    page.context.close()


def choose_with_the_keyboard(page: Page, key: str) -> None:
    """Tab to the control of the theme, then press this key on it."""
    for _ in range(5):
        page.keyboard.press("Tab")
        if page.evaluate("() => document.activeElement.id") == CONTROL[1:]:
            break
    assert page.evaluate("() => document.activeElement.id") == CONTROL[1:]
    page.keyboard.press(key)


def test_the_keyboard_alone_chooses_the_theme_on_the_front_page_and_the_choice_carries_to_the_french_privacy_page(
    browser, site_url
):
    errors: list[str] = []
    page = open_site(browser, site_url, "light", errors=errors)
    light = theme_colours(False).page
    dark = theme_colours(True).page
    wait_for_charts(page, light, "basemap-light-en-")
    page.evaluate("() => { window.sameDocument = true; }")
    assert page.evaluate(CONTROL_VALUE) == "system"

    choose_with_the_keyboard(page, "End")

    charts = wait_for_charts(page, dark, "basemap-dark-en-")
    assert page.evaluate("() => window.sameDocument") is True
    assert page_background(page) == css_rgb(dark)
    assert charts["points-map"]["maps"] == 1
    assert page.evaluate(STORED_CHOICE) == "dark"

    page.goto(f"{site_url}/fr/privacy/")

    assert page.evaluate(CONTROL_VALUE) == "dark"
    assert page_background(page) == css_rgb(dark)

    choose_with_the_keyboard(page, "Home")

    page.wait_for_function(
        f"() => localStorage.getItem({THEME_KEY!r}) === null", timeout=SETTLE_MS
    )
    assert page.evaluate(CONTROL_VALUE) == "system"
    assert page_background(page) == css_rgb(light)

    page.go_back()

    wait_for_charts(page, light, "basemap-light-en-")
    assert page.evaluate(CONTROL_VALUE) == "system"
    assert errors == []
    page.context.close()


def test_a_stored_dark_choice_gives_the_dark_colours_to_the_french_privacy_page_when_its_body_element_is_added(
    browser, site_url
):
    errors: list[str] = []
    page = open_site(
        browser,
        site_url,
        "light",
        stored="dark",
        init_scripts=(BODY_BACKGROUND,),
        errors=errors,
        path="fr/privacy/",
    )
    page.wait_for_selector("footer")

    assert page.evaluate("() => window.bodyBackground") == css_rgb(
        theme_colours(True).page
    )
    assert page.evaluate(CONTROL_VALUE) == "dark"
    assert errors == []
    page.context.close()


BAND_BOXES = """() => ['.band img', '#theme-choice', '.languages'].map((selector) => {
    const box = document.querySelector(selector).getBoundingClientRect();
    return {selector, left: box.left, right: box.right, width: box.width};
})"""
"""The boxes of the logo, the control and the language switch in the band."""


@pytest.mark.parametrize("path", ["en/", "fr/privacy/"])
@pytest.mark.parametrize("device", ["320", "phone"])
def test_the_band_holds_the_logo_the_control_and_the_language_switch_with_no_horizontal_scroll_on_a_phone(
    browser, playwright: Playwright, site_url, device, path
):
    arguments = (
        {"viewport": {"width": 320, "height": 640}}
        if device == "320"
        else {**playwright.devices["iPhone 13"], "device_scale_factor": 1}
    )
    page = open_site(browser, site_url, "light", path=path, context_args=arguments)
    if path == "en/":
        wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    page.wait_for_selector("footer")
    width = page.evaluate("() => document.documentElement.clientWidth")

    boxes = page.evaluate(BAND_BOXES)

    assert all(box["width"] > 0 for box in boxes)
    assert all(0 <= box["left"] and box["right"] <= width for box in boxes)
    assert page.evaluate("() => document.documentElement.scrollWidth") <= width
    page.context.close()


def test_the_page_sends_one_wake_request_on_load_and_shows_no_error_when_the_dashboard_is_down(
    browser, site_url
):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    requested: list[str] = []
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def refuse(route: Route) -> None:
        requested.append(route.request.url)
        route.abort()

    def refuse_live_site(route: Route) -> None:
        live.append(route.request.url)
        route.abort()

    live: list[str] = []
    page.route(f"{SITE_URL}**", refuse_live_site)
    serve_static_locally(page, site_url)
    page.route(f"{DASHBOARD_URL}/**", refuse)
    page.goto(f"{site_url}/en/")
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")

    assert requested == [f"{DASHBOARD_URL}/_stcore/health"]
    assert live == []
    assert errors == []
    assert page.locator("text=The dashboard can take about one minute").count() == 1
    context.close()


def test_the_front_page_and_the_privacy_page_set_no_cookie_and_no_stored_value_and_request_only_the_named_hosts(
    browser, site_url
):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    hosts: set[str] = set()
    page.on("request", lambda request: hosts.add(urlsplit(request.url).hostname or ""))
    page.route(f"{DASHBOARD_URL}/**", lambda route: route.abort())
    serve_static_locally(page, site_url)

    for path in ("en/", "en/privacy/"):
        page.goto(f"{site_url}/{path}")
        page.wait_for_load_state("networkidle")
        stored = page.evaluate("() => localStorage.length + sessionStorage.length")

        assert stored == 0
        assert context.cookies() == []

    assert {"tiles.openfreemap.org"} <= hosts
    assert hosts <= {
        "127.0.0.1",
        urlsplit(DASHBOARD_URL).hostname,
        urlsplit(SITE_URL).hostname,
        "tiles.openfreemap.org",
    }
    context.close()


LATEST_BOXES = """() => [...document.querySelectorAll('.latest .title')].map((title) => {
    const box = title.getBoundingClientRect();
    return {right: box.right, height: box.height,
        line: parseFloat(getComputedStyle(title).lineHeight)};
})"""
"""The box and the line height of the title of each of the newest incidents."""


@pytest.mark.parametrize("device", ["320", "phone"])
def test_the_newest_incidents_are_in_view_with_wrapped_titles_and_no_horizontal_scroll_on_a_phone(
    browser, playwright: Playwright, site_url, device
):
    arguments = (
        {"viewport": {"width": 320, "height": 640}}
        if device == "320"
        else {**playwright.devices["iPhone 13"], "device_scale_factor": 1}
    )
    page = open_site(browser, site_url, "light", context_args=arguments)
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    page.wait_for_selector("footer")
    width = page.evaluate("() => document.documentElement.clientWidth")

    boxes = page.evaluate(LATEST_BOXES)

    assert len(boxes) == 5
    assert page.locator(".latest").is_visible()
    assert all(box["right"] <= width for box in boxes)
    assert any(box["height"] > 1.5 * box["line"] for box in boxes)
    assert page.evaluate("() => document.documentElement.scrollWidth") <= width
    page.context.close()


FIGURE_FAULTS = """() => {
    const faults = [];
    const items = [...document.querySelectorAll('.figures li')];
    const tops = new Set(items.map((item) => Math.round(item.getBoundingClientRect().top)));
    const lefts = new Set(items.map((item) => Math.round(item.getBoundingClientRect().left)));
    items.forEach((item) => {
        const box = item.getBoundingClientRect();
        const walker = document.createTreeWalker(item, NodeFilter.SHOW_TEXT);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            for (const match of node.textContent.matchAll(/\\S+/g)) {
                const range = document.createRange();
                range.setStart(node, match.index);
                range.setEnd(node, match.index + match[0].length);
                const rects = [...range.getClientRects()];
                if (rects.length > 1) faults.push('broken: ' + match[0]);
                if (rects.some((rect) => rect.right > box.right || rect.left < box.left)) {
                    faults.push('outside: ' + match[0]);
                }
            }
        }
    });
    return {
        rows: tops.size,
        columns: lefts.size,
        faults,
        scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    };
}"""
"""Read how the four figures stand: the number of rows and of columns, the words that break or leave their box, and the sideways scroll."""


@pytest.mark.parametrize("path", ["en/", "fr/"])
@pytest.mark.parametrize("width", [320, 360, 390, 430])
def test_the_four_figures_stand_two_by_two_on_a_phone_with_no_word_cut_and_no_sideways_scroll(
    browser, site_url, width, path
):
    page = open_site(
        browser,
        site_url,
        "light",
        path=path,
        context_args={"viewport": {"width": width, "height": 800}},
    )

    seen = page.evaluate(FIGURE_FAULTS)

    assert seen == {"rows": 2, "columns": 2, "faults": [], "scroll": 0}
    page.context.close()


TITLE_BOX = """() => {
    const box = document.querySelector('h1').getBoundingClientRect();
    return {width: box.width, height: box.height};
}"""
"""Read the size of the box of the level 1 heading."""


def test_the_front_page_has_one_level_1_heading_with_the_site_name_that_takes_no_room_on_a_phone_and_shows_on_a_wide_window(
    browser, site_url
):
    phone = open_site(
        browser,
        site_url,
        "light",
        context_args={"viewport": {"width": 390, "height": 800}},
    )
    headings = phone.get_by_role("heading", level=1)
    expect(headings).to_have_count(1)
    expect(headings).to_have_text(site.SITE_NAME)
    assert phone.evaluate(TITLE_BOX) == {"width": 1, "height": 1}
    phone.context.close()

    wide = open_site(browser, site_url, "light")
    assert wide.evaluate(TITLE_BOX)["height"] > 20
    wide.context.close()


def test_the_title_of_the_privacy_page_is_visible_on_a_phone(browser, site_url):
    page = open_site(
        browser,
        site_url,
        "light",
        path="en/privacy/",
        context_args={"viewport": {"width": 390, "height": 800}},
    )

    assert page.evaluate(TITLE_BOX)["height"] > 20
    page.context.close()


OPEN_TABLES = (
    "() => document.querySelectorAll('details').forEach((box) => { box.open = true; })"
)
"""Open each `details` element of the page, so that the scan and the layout reach the tables."""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize(
    "path", ["en/", "fr/", "en/privacy/", "fr/privacy/"], ids=lambda path: path
)
def test_the_axe_scan_finds_no_fault_on_each_page_in_both_languages_and_themes_with_the_tables_open(
    browser, site_url, scheme, path
):
    page = open_site(browser, site_url, scheme, path=path)
    code = path[:2]
    if path.count("/") == 1:
        wait_for_charts(
            page, theme_colours(scheme == "dark").page, f"basemap-{scheme}-{code}-"
        )
    page.wait_for_selector("footer")
    page.evaluate(OPEN_TABLES)

    assert axe_faults(page, scheme) == []
    page.context.close()


@pytest.mark.parametrize(
    ("scheme", "path"), [("light", "en/"), ("dark", "fr/")], ids=["en-light", "fr-dark"]
)
def test_no_text_of_the_front_page_is_under_the_buttons_of_a_chart_and_their_icons_show_on_a_phone(
    browser, playwright: Playwright, site_url, scheme, path
):
    phone = {**playwright.devices["iPhone 13"], "device_scale_factor": 1}
    page = open_site(browser, site_url, scheme, path=path, context_args=phone)
    colour = theme_colours(scheme == "dark").page
    wait_for_charts(page, colour, f"basemap-{scheme}-{path[:2]}-")

    expect(page.locator(".modebar-btn .icon").first).to_be_visible()
    assert button_bar_faults(page, scheme) == []
    page.context.close()


@pytest.mark.parametrize("device", ["320", "phone"])
def test_the_table_of_the_timeline_scrolls_in_its_block_with_its_hint_on_a_phone_only(
    browser, playwright: Playwright, site_url, device
):
    arguments = (
        {"viewport": {"width": 320, "height": 640}}
        if device == "320"
        else {**playwright.devices["iPhone 13"], "device_scale_factor": 1}
    )
    page = open_site(browser, site_url, "light", context_args=arguments)
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    page.evaluate(OPEN_TABLES)
    width = page.evaluate("() => document.documentElement.clientWidth")

    assert page.evaluate("() => document.documentElement.scrollWidth") <= width
    hint = page.locator(".scroll-hint")
    expect(hint).to_be_visible()
    page.locator(".table-scroll").hover()
    page.mouse.wheel(1000, 0)
    expect(page.locator("table th[scope=col]").last).to_be_in_viewport()
    expect(page.locator("table tbody th[scope=row]").first).to_be_in_viewport(ratio=1)
    page.set_viewport_size({"width": 1280, "height": 900})
    expect(hint).to_be_hidden()
    page.context.close()


FOCUSED_RING = """() => {
    const style = getComputedStyle(document.activeElement);
    return {
        mode: document.activeElement.classList.contains('modebar-btn'),
        colour: style.outlineColor,
        width: style.outlineWidth,
        style: style.outlineStyle,
    };
}"""
"""Read whether the focused element is a button of a chart bar, and its outline."""


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_keyboard_focus_on_a_button_of_a_chart_bar_shows_the_link_ring_of_the_page(
    browser, site_url, dark
):
    colours = theme_colours(dark)
    page = open_site(browser, site_url, "dark" if dark else "light")
    wait_for_charts(page, colours.page, f"basemap-{'dark' if dark else 'light'}-en-")
    for _ in range(12):
        page.keyboard.press("Tab")
        ring = page.evaluate(FOCUSED_RING)
        if ring["mode"]:
            break

    assert ring == {
        "mode": True,
        "colour": css_rgb(colours.link),
        "width": "2px",
        "style": "solid",
    }
    page.context.close()


READ_BARS = r"""() => Object.fromEntries(['timeline', 'points-map'].map((id) => [id,
    [...document.getElementById(id).querySelectorAll('.modebar-btn')].map(
        (button) => button.getAttribute('data-title').replace(/ \(v[0-9.]+\)$/, ''))]))"""
"""The titles of the buttons of the bar of each chart, in order."""


@pytest.mark.parametrize(
    ("path", "download", "pan", "zoom_in", "zoom_out", "reset", "logo"),
    [
        (
            "en/",
            "Download plot as a PNG",
            "Pan",
            "Zoom in",
            "Zoom out",
            "Reset view",
            "Produced with Plotly.js",
        ),
        (
            "fr/",
            "Télécharger le graphique en PNG",
            "Déplacer",
            "Zoom avant",
            "Zoom arrière",
            "Réinitialiser la vue",
            "Réalisé avec Plotly.js",
        ),
    ],
    ids=["en", "fr"],
)
def test_the_bar_of_each_chart_keeps_its_buttons_in_the_language_of_the_page(
    browser, site_url, path, download, pan, zoom_in, zoom_out, reset, logo
):
    page = open_site(browser, site_url, "light", path=path)
    wait_for_charts(page, theme_colours(False).page, f"basemap-light-{path[:2]}-")

    bars = page.evaluate(READ_BARS)

    assert bars == {
        "timeline": [download, logo],
        "points-map": [download, pan, zoom_in, zoom_out, reset, logo],
    }
    page.context.close()


@pytest.mark.parametrize(
    ("path", "notice"),
    [
        ("en/", "Double-click on legend to isolate one trace"),
        ("fr/", "Double-cliquez sur une entrée de la légende pour n’afficher qu’elle"),
    ],
    ids=["en", "fr"],
)
def test_the_notice_after_the_first_click_in_a_legend_is_in_the_language_of_the_page(
    browser, site_url, path, notice
):
    page = open_site(browser, site_url, "light", path=path)
    wait_for_charts(page, theme_colours(False).page, f"basemap-light-{path[:2]}-")

    page.locator("#timeline .legend .traces").first.click()

    expect(page.locator(".plotly-notifier")).to_contain_text(notice)
    page.context.close()


MAP_VIEW = """() => {
    const map = document.getElementById('points-map')._fullLayout.map._subplot.map;
    return {...map.getCenter(), zoom: map.getZoom()};
}"""
"""Read the centre and the zoom of the map."""

MAP_EXISTS = """() => {
    const layout = document.getElementById('points-map')._fullLayout;
    return Boolean(layout && layout.map._subplot && layout.map._subplot.map);
}"""
"""True when Plotly has made the map, which can still wait for its tiles."""

MAP_AT_REST = """() => {
    const map = document.getElementById('points-map')._fullLayout.map._subplot.map;
    return !map.isMoving();
}"""
"""True when no gesture, no glide after a gesture and no zoom moves the map."""

MAP_ZOOM_IN = "#points-map .modebar-btn[data-val=in]"
"""The selector of the zoom button of the map."""

MAP_RESET = "#points-map .modebar-btn[data-attr=reset]"
"""The selector of the button that brings back the first view of the map."""

SCROLL_TOP = "() => window.scrollY"
"""Read the scroll of the page."""

PAGE_AT_REST = """() => new Promise((done) => {
    let last = scrollY;
    let still = 0;
    const look = () => {
        still = scrollY === last ? still + 1 : 0;
        last = scrollY;
        if (still === 10) done(); else requestAnimationFrame(look);
    };
    look();
})"""
"""Wait until the page no longer glides after a swipe: the same scroll in ten frames."""

GESTURES_ON = """() => document.getElementById('points-map')._fullLayout.map._subplot
    .map.cooperativeGestures.isEnabled()"""
"""Say whether one finger scrolls the page over the map."""

WATCH_HINT = """() => {
    window.hint = null;
    const look = () => {
        const screen = document.querySelector('.maplibregl-cooperative-gesture-screen');
        const style = screen && getComputedStyle(screen);
        if (style && style.opacity === '1') {
            window.hint = {
                text: screen.innerText.trim(),
                colour: style.color,
                veil: style.backgroundColor,
            };
        } else {
            requestAnimationFrame(look);
        }
    };
    look();
}"""
"""A script for the open page that keeps the hint of the map from the first frame that shows it whole.

It reads the computed opacity: MapLibre removes the class of the hint 100 ms after each
blocked move, and the hint fades one second later."""

HINT_CONTRAST = """({colour, veil}) => {
    const {Color, flattenColors, getContrast} = axe.commons.color;
    const read = (text) => { const made = new Color(); made.parseString(text); return made; };
    return getContrast(flattenColors(read(veil), read('#ffffff')), read(colour));
}"""
"""The contrast of the hint with its veil over white, with the colour maths of axe.

No colour of the map is lighter than white, so the hint has at least this contrast on
each part of the map in both themes."""

REMOVE_ENABLE = """document.addEventListener('DOMContentLoaded', () => {
    const div = document.getElementById('points-map');
    div._fullLayout.map._subplot.map.cooperativeGestures.enable = undefined;
})"""
"""An init script that takes the `enable` function from the gestures of the map in the light theme, before the page calls it."""


def open_on_a_phone(
    browser: Browser, playwright: Playwright, site_url: str, scheme: str, **options: Any
) -> Page:
    """Open the front page on a phone and wait until its charts are drawn, or until its map exists when the tiles are held."""
    phone = {**playwright.devices["iPhone 13"], "device_scale_factor": 1}
    page = open_site(browser, site_url, scheme, context_args=phone, **options)
    if options.get("held_tiles") is not None:
        page.wait_for_function(MAP_EXISTS, timeout=SETTLE_MS)
        return page
    code = options.get("path", "en/")[:2]
    wait_for_charts(
        page, theme_colours(scheme == "dark").page, f"basemap-{scheme}-{code}-"
    )
    return page


def middle_of_the_map(page: Page) -> tuple[float, float]:
    """Put the map in the middle of the window and return its middle, in the window."""
    x, y = page.evaluate(
        """() => {
            const map = document.getElementById('points-map');
            map.scrollIntoView({block: 'center', behavior: 'instant'});
            const box = map.getBoundingClientRect();
            return [box.left + box.width / 2, box.top + box.height / 2];
        }"""
    )
    return x, y


def wait_for_a_new_view(page: Page, before: dict[str, float]) -> dict[str, float]:
    """Wait until the map has another centre or zoom than this one and rests, and return its view."""
    page.wait_for_function(
        f"""(before) => ({MAP_AT_REST})()
            && JSON.stringify(({MAP_VIEW})()) !== JSON.stringify(before)""",
        arg=before,
        timeout=SETTLE_MS,
    )
    return page.evaluate(MAP_VIEW)


def one_finger_scrolls_the_page(page: Page) -> None:
    """Swipe up on the map with one finger, wait until the page has scrolled and rests, and check that the map kept its view."""
    finger = middle_of_the_map(page)
    top, view = page.evaluate(SCROLL_TOP), page.evaluate(MAP_VIEW)

    swipe_up(page, finger)

    page.wait_for_function(f"(top) => ({SCROLL_TOP})() > top + 50", arg=top)
    page.evaluate(PAGE_AT_REST)
    assert page.evaluate(MAP_VIEW) == view


@pytest.mark.parametrize(
    ("scheme", "path", "hint"),
    [
        ("light", "en/", "Use two fingers to move the map"),
        pytest.param(
            "dark",
            "fr/",
            "Utilisez deux doigts pour déplacer la carte",
            marks=pytest.mark.real_french,
        ),
    ],
    ids=["en-light", "fr-dark"],
)
def test_on_a_phone_one_finger_on_the_map_scrolls_the_page_with_a_hint_and_two_fingers_move_the_map_and_its_buttons_then_work(
    browser, playwright: Playwright, site_url, scheme, path, hint
):
    page = open_on_a_phone(browser, playwright, site_url, scheme, path=path)
    first = page.evaluate(MAP_VIEW)
    page.evaluate(WATCH_HINT)

    one_finger_scrolls_the_page(page)

    shown = page.wait_for_function("() => window.hint").json_value()
    assert shown["text"] == hint
    page.evaluate(Axe().axe_script)
    assert page.evaluate(HINT_CONTRAST, shown) >= 4.5

    x, y = middle_of_the_map(page)
    top = page.evaluate(SCROLL_TOP)
    swipe_up(page, (x - 40, y), (x + 40, y))
    moved = wait_for_a_new_view(page, first)
    assert moved["lat"] != first["lat"]
    assert page.evaluate(SCROLL_TOP) == top

    page.locator(MAP_ZOOM_IN).click()
    zoomed = wait_for_a_new_view(page, moved)
    assert zoomed["zoom"] > moved["zoom"]
    page.locator(MAP_RESET).click()
    assert wait_for_a_new_view(page, zoomed) == pytest.approx(first)
    page.context.close()


def test_after_a_change_of_theme_one_finger_on_the_map_still_scrolls_the_page_on_a_phone(
    browser, playwright: Playwright, site_url
):
    page = open_on_a_phone(browser, playwright, site_url, "light")

    page.evaluate("() => chooseTheme('dark')")
    wait_for_charts(page, theme_colours(True).page, "basemap-dark-en-")

    one_finger_scrolls_the_page(page)
    page.context.close()


def test_on_a_phone_one_finger_scrolls_the_page_also_before_the_tiles_of_the_map_arrive_and_the_reset_then_gives_the_first_view(
    browser, playwright: Playwright, site_url
):
    held_tiles: list[Route] = []
    page = open_on_a_phone(browser, playwright, site_url, "dark", held_tiles=held_tiles)
    first = page.evaluate(MAP_VIEW)

    one_finger_scrolls_the_page(page)

    assert held_tiles
    release_tiles(page, held_tiles)
    wait_for_charts(page, theme_colours(True).page, "basemap-dark-en-")
    page.locator(MAP_ZOOM_IN).click()
    zoomed = wait_for_a_new_view(page, first)
    page.locator(MAP_RESET).click()
    assert wait_for_a_new_view(page, zoomed) == pytest.approx(first)
    page.context.close()


def test_where_the_gestures_cannot_be_turned_on_the_map_has_its_points_one_finger_moves_it_and_the_page_has_no_error(
    browser, playwright: Playwright, site_url
):
    errors: list[str] = []
    page = open_on_a_phone(
        browser,
        playwright,
        site_url,
        "light",
        init_scripts=(REMOVE_ENABLE,),
        errors=errors,
    )
    finger = middle_of_the_map(page)
    first = page.evaluate(MAP_VIEW)

    swipe_up(page, finger)

    moved = wait_for_a_new_view(page, first)
    assert moved["lat"] != first["lat"]
    page.locator(MAP_ZOOM_IN).click()
    assert wait_for_a_new_view(page, moved)["zoom"] > moved["zoom"]
    assert errors == []
    page.context.close()


def test_in_a_desktop_window_the_mouse_drags_the_map_and_the_gestures_are_off(
    browser, site_url
):
    page = open_site(browser, site_url, "light")
    wait_for_charts(page, theme_colours(False).page, "basemap-light-en-")
    x, y = middle_of_the_map(page)
    first = page.evaluate(MAP_VIEW)

    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y - 100, steps=5)
    page.mouse.up()

    assert wait_for_a_new_view(page, first)["lat"] != first["lat"]
    assert page.evaluate(GESTURES_ON) is False
    page.context.close()
