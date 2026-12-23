"""The checks of one opened page: every page load calls `check_page`, and only it.

A later check of a page (for example an accessibility scan) goes in `check_page`,
so no test has to change.
"""

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

PROBE = """() => {
    const app = document.querySelector('[data-testid="stApp"]');
    const charts = [...document.querySelectorAll('[data-testid="stPlotlyChart"]')];
    return {
        state: app ? app.getAttribute('data-test-script-state') : null,
        containers: document.querySelectorAll('[data-testid="stElementContainer"]').length,
        loading: document.querySelectorAll('[data-testid="stSkeleton"]').length,
        exceptions: document.querySelectorAll('[data-testid="stException"]').length,
        titles: document.querySelectorAll('h1').length,
        footerLinks: document.querySelectorAll('.st-key-footer-links a').length,
        charts: charts.length,
        drawn: charts.filter((c) => c.querySelector('.js-plotly-plot .main-svg')).length,
    };
}"""

SETTLED = f"""() => {{
    const probe = ({PROBE})();
    return probe.state === 'notRunning' && probe.containers > 0 && probe.loading === 0
        && (probe.exceptions > 0 || (probe.footerLinks > 0 && probe.drawn === probe.charts));
}}"""


def faults_of(probe: dict[str, int | str | None]) -> list[str]:
    """Return the faults that a probe of a page shows, empty when the page is whole."""
    faults = []
    if probe["state"] != "notRunning":
        faults.append(f"the script has not finished (state {probe['state']})")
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


def check_page(page: Page, name: str, timeout_ms: int = 60_000) -> None:
    """Wait until the page is settled, then check its key elements.

    The page is settled when the script has finished, no element is loading and the footer shows and
    each chart element holds a drawn chart, or when an error banner shows.

    Args:
        page: A page that has been told to load the address.
        name: The page, as the fault message names it.
        timeout_ms: The longest wait for a settled page, in milliseconds.

    Raises:
        AssertionError: The page shows a fault; the message names the page and
            lists each fault.
    """
    try:
        page.wait_for_function(SETTLED, timeout=timeout_ms)
    except PlaywrightError:
        pass
    faults = faults_of(page.evaluate(PROBE))
    assert not faults, f"{name}: " + "; ".join(faults)
