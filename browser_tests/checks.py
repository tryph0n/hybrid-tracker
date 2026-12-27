"""The checks of one opened page: every page load calls `check_page`, and only it.

A later check of a page goes in `check_page`, so no test has to change.
"""

import json
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, NamedTuple

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page
from probe import PROBE

from tracker.paths import ROOT

CONFIG = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())


def colour_of(theme: str, name: str) -> str:
    """Return a colour of a theme in the config, as the browser computes it."""
    code = CONFIG["theme"][theme][name].lstrip("#")
    red, green, blue = (int(code[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgb({red}, {green}, {blue})"


def background_of(theme: str) -> str:
    """Return the background of a theme in the config, as the browser computes it."""
    return colour_of(theme, "backgroundColor")


SCROLL_SELECTOR = '[data-testid="stMain"]'
"""The scroll container of Streamlit."""

SETTLED = f"""() => {{
    const probe = ({PROBE})();
    return probe.state === 'notRunning' && probe.containers > 0 && probe.loading === 0
        && (probe.exceptions > 0 || (probe.footerLinks > 0 && probe.drawn === probe.charts));
}}"""

PAGE_HEIGHT = (
    """() => {
    const main = document.querySelector('"""
    + SCROLL_SELECTOR
    + """');
    return main ? main.scrollHeight : 0;
}"""
)


def watch(page: Page) -> list[str]:
    """Record the script errors, failed requests and console errors of a page.

    Returns:
        A list that grows as the page reports; `check_page` adds it to a fault.
    """
    events: list[str] = []
    page.on("pageerror", lambda error: events.append(f"page error: {error}"))
    page.on(
        "requestfailed",
        lambda request: events.append(
            f"request failed: {request.url} ({request.failure})"
        ),
    )
    page.on(
        "console",
        lambda message: (
            events.append(f"console error: {message.text}")
            if message.type == "error"
            else None
        ),
    )
    return events


def mounted(page: Page, timeout_ms: int) -> bool:
    """Say whether the app mounted: its root element exists within the time."""
    try:
        page.wait_for_selector('[data-testid="stApp"]', timeout=timeout_ms)
    except PlaywrightError:
        return False
    return True


def faults_of(probe: dict[str, int | str | None], theme: str) -> list[str]:
    """Return the faults that a probe of a page shows, empty when the page is whole."""
    faults = []
    if probe["state"] != "notRunning":
        faults.append(f"the script has not finished (state {probe['state']})")
    expected = background_of(theme)
    if probe["background"] != expected:
        faults.append(
            f"background {probe['background']} is not the {theme} theme ({expected})"
        )
    if probe["loading"]:
        faults.append(f"{probe['loading']} element(s) still loading")
    if probe["exceptions"]:
        faults.append(f"{probe['exceptions']} error banner(s) (stException)")
    if not probe["titles"]:
        faults.append("no title (h1)")
    if not probe["footerLinks"]:
        faults.append("no footer links")
    if probe["drawn"] != probe["charts"]:
        faults.append(
            f"{probe['charts'] - probe['drawn']} of {probe['charts']} chart "
            "elements hold no drawn chart"
        )
    return faults


SELECTED_SEGMENT_MIN_CONTRAST = 3.5
"""The contrast that a selected segment label keeps in the dark theme (#592)."""

SURROUNDINGS = """(targets) => targets.map((selector) => {
    const node = document.querySelector(selector);
    if (!node) return [false, false];
    const container = node.closest('[data-testid="stElementContainer"]');
    return [
        Boolean(container && container.querySelector('input:disabled')),
        Boolean(
            node.closest('button[data-selected="true"]')
            && node.closest('.st-key-language, .st-key-where')
        ),
    ];
})"""
"""Read, for each node, whether its widget is disabled and whether it is a selected
segment of the language switch or of the "Place" choice."""


class Surroundings(NamedTuple):
    """What the page shows around a node, which axe does not report."""

    disabled: bool
    """The element container of the node holds a disabled input."""
    selected_segment: bool
    """The node is in the selected segment of `language` or `where`."""


def contrast_of(node: dict[str, Any]) -> float | None:
    """Return the lowest contrast ratio that axe measured on a node, if any."""
    ratios = [
        check["data"]["contrastRatio"]
        for check in node.get("any", [])
        if "contrastRatio" in check.get("data", {})
    ]
    return min(ratios) if ratios else None


def is_tolerated(
    rule: str, node: dict[str, Any], theme: str, around: Surroundings
) -> bool:
    """Say whether the scan leaves a node out: the two kinds of `color-contrast` only.

    The text of a disabled widget has no contrast requirement (WCAG 2.2, 1.4.3).
    A selected segment label in the dark theme keeps the limit of #592 only while
    it measures `SELECTED_SEGMENT_MIN_CONTRAST` or more.
    """
    if rule != "color-contrast":
        return False
    if around.disabled:
        return True
    contrast = contrast_of(node)
    return (
        around.selected_segment
        and theme == "dark"
        and contrast is not None
        and contrast >= SELECTED_SEGMENT_MIN_CONTRAST
    )


def axe_faults_of(
    violations: list[dict[str, Any]],
    theme: str,
    surroundings: dict[str, Surroundings],
) -> list[str]:
    """Return one fault for each rule that has a node that the scan keeps.

    Args:
        violations: The `violations` of an axe result.
        theme: The colour scheme of the page.
        surroundings: For the target of each node (its JSON text), what the page
            shows around it. A node with no entry is not tolerated.
    """
    faults = []
    for violation in violations:
        kept = [
            node
            for node in violation["nodes"]
            if not is_tolerated(
                violation["id"],
                node,
                theme,
                surroundings.get(
                    json.dumps(node["target"]), Surroundings(False, False)
                ),
            )
        ]
        if kept:
            elements = ", ".join(
                " ".join(map(str, node["target"])) for node in kept[:3]
            )
            more = f" and {len(kept) - 3} more" if len(kept) > 3 else ""
            faults.append(
                f"axe {violation['id']} on {len(kept)} element(s): {elements}{more}"
            )
    return faults


def axe_faults(page: Page, theme: str) -> list[str]:
    """Scan a page with axe and return its faults, empty when it has none.

    The scan leaves out the two kinds of `color-contrast` nodes of `is_tolerated`
    and nothing else: it passes no axe context, because an excluded element is
    left out of every rule. It is a function of its own, so that a page that does
    not use `check_page` can call it.

    The page grows to its whole height for the scan: Streamlit scrolls inside a
    clipped container, and axe leaves out of `color-contrast` each text that is
    outside the visible part of such a container, so a fault below the first
    screen would pass. Axe is not injected in an iframe, so the content of a frame
    is not scanned.
    """
    with whole_page_in_view(page):
        violations = Axe().run(page).response["violations"]
    contrast = [
        node["target"]
        for violation in violations
        if violation["id"] == "color-contrast"
        for node in violation["nodes"]
    ]
    # A node in an iframe has a target of several selectors, and a node in a shadow
    # root has a list as its one selector: the page reading does not follow either,
    # so axe_faults_of keeps the node.
    single = [
        target[0]
        for target in contrast
        if len(target) == 1 and isinstance(target[0], str)
    ]
    around = page.evaluate(SURROUNDINGS, single) if single else []
    surroundings = {
        json.dumps([selector]): Surroundings(*flags)
        for selector, flags in zip(single, around, strict=True)
    }
    return axe_faults_of(violations, theme, surroundings)


CUT_TEXTS = """async () => {
    await document.fonts.ready;
    const hosts = '[data-testid="stMetric"], [data-testid="stPageLink"]';
    const cut = [];
    for (const host of document.querySelectorAll(hosts)) {
        for (const text of host.querySelectorAll('p')) {
            let box = text;
            while (box !== host && getComputedStyle(box).overflowX === 'visible') {
                box = box.parentElement;
            }
            const whole = document.createRange();
            whole.selectNodeContents(text);
            const width = whole.getBoundingClientRect().width;
            if (width > box.getBoundingClientRect().width + 0.5) cut.push(text.textContent);
        }
    }
    return cut;
}"""
"""Read the texts of the tiles and the page links that are wider than their box.

Streamlit writes each of these texts on one line in a paragraph, and an element
around it hides what does not fit. A range over the paragraph gives the width of
the whole text, also of the hidden part. The half pixel is the rounding of the
browser."""


def cut_text_faults(page: Page) -> list[str]:
    """Return one fault that quotes each text that a tile or a page link cuts, or none.

    The check reads every tile and page link that the page shows, so a new one
    needs no change here. A closed expander of the Actors page holds no link yet: open it first.
    """
    cut = page.evaluate(CUT_TEXTS)
    if not cut:
        return []
    return ["text cut in a tile or a link: " + ", ".join(f'"{text}"' for text in cut)]


BUTTON_BARS = '.modebar-group, [data-testid="stElementToolbarButtonContainer"]'
"""The button bars: a group of the buttons of a chart, and the toolbar of a table."""

COVERED_TEXTS = """(selector) => {
    const bars = [...document.querySelectorAll(selector)]
        .filter((bar) => bar.checkVisibility({visibilityProperty: true}))
        .map((bar) => [bar, bar.getBoundingClientRect()]);
    const overlap = (a, b) =>
        Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5
        && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5;
    const covered = new Set();
    const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (texts.nextNode()) {
        const text = texts.currentNode;
        const seen = {visibilityProperty: true, opacityProperty: true};
        if (!text.data.trim() || !text.parentElement.checkVisibility(seen)) continue;
        const range = document.createRange();
        range.selectNodeContents(text);
        const lines = [...range.getClientRects()];
        const under = ([bar, box]) =>
            !bar.contains(text) && lines.some((line) => overlap(line, box));
        if (bars.some(under)) covered.add(text.data.trim());
    }
    return [...covered];
}"""
"""Read the texts that have a line under a button bar.

A desktop browser shows a bar only on hover, so a bar with no opacity counts too. The
half pixel is the rounding of the browser."""

ICON_CONTRASTS = """(background) => {
    const {Color, getContrast} = axe.commons.color;
    const colour = (text) => { const read = new Color(); read.parseString(text); return read; };
    return [...document.querySelectorAll('.modebar-btn .icon path')].map(
        (icon) => getContrast(colour(background), colour(getComputedStyle(icon).fill)));
}"""
"""Read the contrast of each icon of the chart buttons, with the colour maths of axe."""

ICON_MIN_CONTRAST = 3
"""The contrast of the icon of a button with its background (WCAG 2.2, 1.4.11).

axe has no rule for it."""


def button_bar_faults(page: Page, theme: str) -> list[str]:
    """Return the faults of the button bars of the charts and tables, or none.

    One fault quotes each text that a bar covers. The other gives the lowest contrast
    of the icons of the chart buttons, when it is under `ICON_MIN_CONTRAST`. The check
    reads every bar that the page holds, so a new chart or table needs no change here.
    It does not see what a canvas draws: the cells of a table and the labels of a map.
    """
    faults = []
    covered = page.evaluate(COVERED_TEXTS, BUTTON_BARS)
    if covered:
        faults.append(
            "text under a button bar: " + ", ".join(f'"{text}"' for text in covered)
        )
    page.evaluate(Axe().axe_script)
    contrasts = page.evaluate(ICON_CONTRASTS, background_of(theme))
    if contrasts and min(contrasts) < ICON_MIN_CONTRAST:
        faults.append(f"icon of a chart button at {min(contrasts):.2f}:1")
    return faults


def check_page(
    page: Page,
    name: str,
    theme: str,
    timeout_ms: int,
    events: list[str] | None = None,
) -> None:
    """Wait until the page is settled, then check its key elements.

    The page is settled when the script has finished, no element is loading and
    the footer shows and each chart element holds a drawn chart, or when an error
    banner shows. A page with no fault of its key elements is then scanned with axe
    (`axe_faults`) and read for cut texts (`cut_text_faults`) and for the button
    bars (`button_bar_faults`). A page with such a fault is not scanned: it fails
    anyway, and a scan of a broken page could fail on its own and hide the first cause.

    Args:
        page: A page that has been told to load the address.
        name: The page, as the fault message names it.
        theme: The colour scheme of the browser, a theme of `.streamlit/config.toml`.
        timeout_ms: The longest wait for a settled page, in milliseconds.
        events: What `watch` recorded; it follows the faults in the message.

    Raises:
        AssertionError: The page shows a fault. The first line of the message
            names the page and lists each fault; each next line is one event.
    """
    try:
        page.wait_for_function(SETTLED, timeout=timeout_ms)
    except PlaywrightError:
        pass
    faults = faults_of(page.evaluate(PROBE), theme)
    if not faults:
        faults = (
            axe_faults(page, theme)
            + cut_text_faults(page)
            + button_bar_faults(page, theme)
        )
    if faults:
        raise AssertionError(
            "\n".join([f"{name}: " + "; ".join(faults), *(events or [])])
        )


@contextmanager
def whole_page_in_view(page: Page) -> Iterator[None]:
    """Grow the viewport to the height of the content, and restore it after.

    Streamlit scrolls inside its main element, so a full-page screenshot or a scan
    of the contrast sees only the viewport.
    """
    size = page.viewport_size
    height = page.evaluate(PAGE_HEIGHT)
    if size is None or height <= size["height"]:
        yield
        return
    page.set_viewport_size({"width": size["width"], "height": height})
    try:
        yield
    finally:
        page.set_viewport_size(size)


def screenshot_whole_page(page: Page, path: Path) -> None:
    """Save a screenshot of the whole page."""
    with whole_page_in_view(page):
        page.screenshot(path=path)
