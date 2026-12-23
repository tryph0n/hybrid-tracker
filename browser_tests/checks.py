"""The checks of one opened page: every page load calls `check_page`, and only it.

A later check of a page (for example an accessibility scan) goes in `check_page`,
so no test has to change.
"""

import tomllib
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from tracker.paths import ROOT

CONFIG = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())


def background_of(theme: str) -> str:
    """Return the background of a theme in the config, as the browser computes it."""
    code = CONFIG["theme"][theme]["backgroundColor"].lstrip("#")
    red, green, blue = (int(code[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgb({red}, {green}, {blue})"


CHART_SELECTOR = '[data-testid="stPlotlyChart"]'
SCROLL_SELECTOR = '[data-testid="stMain"]'
"""CHART_SELECTOR is the chart element of Streamlit; SCROLL_SELECTOR is its scroll container."""

PROBE = (
    """() => {
    const app = document.querySelector('[data-testid="stApp"]');
    const charts = [...document.querySelectorAll('"""
    + CHART_SELECTOR
    + """')];
    return {
        state: app ? app.getAttribute('data-test-script-state') : null,
        background: app ? getComputedStyle(app).backgroundColor : null,
        containers: document.querySelectorAll('[data-testid="stElementContainer"]').length,
        loading: document.querySelectorAll('[data-testid="stSkeleton"]').length,
        exceptions: document.querySelectorAll('[data-testid="stException"]').length,
        titles: document.querySelectorAll('h1').length,
        footerLinks: document.querySelectorAll('.st-key-footer-links a').length,
        charts: charts.length,
        drawn: charts.filter((c) => c.querySelector('.js-plotly-plot .main-svg')).length,
    };
}"""
)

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
    banner shows.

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
    if faults:
        raise AssertionError(
            "\n".join([f"{name}: " + "; ".join(faults), *(events or [])])
        )


def screenshot_whole_page(page: Page, path: Path) -> None:
    """Save a screenshot of the whole page.

    Streamlit scrolls inside its main element, so a full-page screenshot shows
    only the viewport. The viewport grows to the height of the content for the
    shot and goes back after it.
    """
    size = page.viewport_size
    height = page.evaluate(PAGE_HEIGHT)
    if size is None or height <= size["height"]:
        page.screenshot(path=path)
        return
    page.set_viewport_size({"width": size["width"], "height": height})
    try:
        page.screenshot(path=path)
    finally:
        page.set_viewport_size(size)
