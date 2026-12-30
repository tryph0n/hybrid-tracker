"""A chosen line of the Incidents table moves the page to the detail, with no popup."""

from collections.abc import Callable

import pytest
from checks import SCROLL_SELECTOR, SETTLED, check_page, watch
from conftest import WIDTHS
from playwright.sync_api import Browser, Page, expect
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app import page_incidents
from tracker.display.pages import INCIDENTS_PATH

HEADING = "Detail of the incident"
FRAME_TITLE = "Moves the page to the detail of the chosen incident"
ALL_FIELDS_TABLE = "All the fields of the chosen incident, one column for each record"
SETTLE_MS = 15_000
"""The longest wait for the page to move after a choice."""
SHOWN_MS = 5_000
"""The wait for one click to show its choice, before the click is tried again."""

GRID_ROW_PX = 35
"""The height of the header and of each line of `st.dataframe` at its default size."""
SELECTION_BOX_X_PX = 14
"""Where the selection box of a line of `st.dataframe` is: a click on a cell does not
choose the line, a click on this box at the left edge does."""

CLICK_TRIES = 3
"""The most clicks on a line before the test fails."""

FIRST_LINE, SECOND_LINE = 2, 4
"""Two lines other than the first one."""

IN_VIEW = (
    """() => {
    const box = document.querySelector('.st-key-"""
    + page_incidents.DETAIL_KEY
    + """ h2').getBoundingClientRect();
    const bar = document.querySelector('[data-testid="stHeader"]').getBoundingClientRect();
    return box.top >= bar.bottom && box.bottom <= window.innerHeight;
}"""
)
"""True when the detail heading is inside the viewport and under the top bar."""

TOP_OF_DOWNLOADS = (
    """() => {
    const main = document.querySelector('"""
    + SCROLL_SELECTOR
    + """');
    const box = document.querySelector('.st-key-download_cc_by').getBoundingClientRect();
    return box.top + main.scrollTop;
}"""
)

HEADING_BOX = """(selector) => {
    const heading = document.querySelector(selector);
    const style = getComputedStyle(heading);
    return [style.paddingTop, style.paddingBottom, heading.getBoundingClientRect().height];
}"""

SCROLL_TO_TOP = (
    """() => { document.querySelector('""" + SCROLL_SELECTOR + """').scrollTop = 0; }"""
)

DETAIL_HEADING = f".st-key-{page_incidents.DETAIL_KEY} h2"


def choose_line(page: Page, position: int, shown: Callable[[], None]) -> None:
    """Click the selection box of a line of the table until `shown` holds.

    The grid is a canvas with no row in the page, so a click can reach it before
    its first paint and do nothing. The click and the check are tried again, up
    to `CLICK_TRIES` times (Playwright for Python has no `to_pass`).

    Args:
        page: The page of the Incidents table.
        position: The position of the line, from 0.
        shown: Asserts, with `expect`, that the choice is drawn.
    """
    table = page.locator('[data-testid="stDataFrame"]').first

    for attempt in range(CLICK_TRIES):
        table.click(
            position={
                "x": SELECTION_BOX_X_PX,
                "y": GRID_ROW_PX * (position + 1) + GRID_ROW_PX / 2,
            }
        )
        try:
            shown()
        except AssertionError:
            if attempt == CLICK_TRIES - 1:
                raise
        else:
            return


def moves_into_view(page: Page) -> bool:
    """Say whether the detail heading comes into view within the wait."""
    try:
        page.wait_for_function(IN_VIEW, timeout=SETTLE_MS)
    except PlaywrightTimeout:
        return False
    return True


def detail_text(page: Page) -> str:
    """The text of the first source block of the detail."""
    return page.locator('[data-testid="stTable"]').first.inner_text()


@pytest.mark.parametrize("width", WIDTHS)
def test_each_new_choice_moves_the_page_to_the_detail(open_page, width):
    with open_page(
        INCIDENTS_PATH, "lang=en", name=f"incidents-detail-{width}", width=width
    ) as page:
        heading = page.get_by_role("heading", name=HEADING)
        choose_line(page, FIRST_LINE, lambda: expect(heading).to_be_attached())
        assert moves_into_view(page)
        first = detail_text(page)
        assert page.get_by_role("dialog").count() == 0

        page.evaluate(SCROLL_TO_TOP)
        choose_line(
            page,
            SECOND_LINE,
            lambda: expect(
                page.locator('[data-testid="stTable"]').first
            ).not_to_have_text(first, timeout=SHOWN_MS),
        )
        assert moves_into_view(page)
        assert page.get_by_role("dialog").count() == 0


@pytest.mark.parametrize(("width", "theme"), [("desktop", "light"), ("phone", "dark")])
def test_the_open_detail_of_an_incident_passes_the_page_check(
    open_page, check_timeout_ms, width, theme
):
    name = f"incidents-all-fields-{width}-{theme}"
    with open_page(
        INCIDENTS_PATH, "lang=en", name=name, theme=theme, width=width
    ) as page:
        heading = page.get_by_role("heading", name=HEADING)
        choose_line(page, FIRST_LINE, lambda: expect(heading).to_be_attached())
        page.get_by_text("All fields", exact=True).click()
        expect(page.get_by_role("table", name=ALL_FIELDS_TABLE)).to_be_visible()

        check_page(page, f"{name}, with a line chosen", theme, check_timeout_ms)


@pytest.mark.parametrize("width", WIDTHS)
def test_the_frame_is_hidden_and_leaves_the_page_where_it_is(open_page, width):
    with open_page(
        INCIDENTS_PATH, "lang=en", name=f"incidents-frame-{width}", width=width
    ) as page:
        frame = page.locator(f'iframe[title="{FRAME_TITLE}"]')
        choose_line(page, FIRST_LINE, lambda: expect(frame).to_be_attached())
        assert frame.get_attribute("tabindex") == "-1"
        assert frame.bounding_box()["height"] <= 1
        assert moves_into_view(page)
        page.wait_for_function(SETTLED, timeout=SETTLE_MS)

        downloads = page.evaluate(TOP_OF_DOWNLOADS)
        page.evaluate(
            """(title) => document.querySelector(`iframe[title="${title}"]`)
                .closest('[data-testid="stElementContainer"]').remove()""",
            FRAME_TITLE,
        )
        assert page.evaluate(TOP_OF_DOWNLOADS) == downloads

        order = page.evaluate(
            """() => [...document.querySelectorAll(
                '[data-testid="stAlert"], [data-testid="stDataFrame"], '
                + '.st-key-incidents_detail, .st-key-download_cc_by')]
                .map((e) => e.getBoundingClientRect().top + window.scrollY)"""
        )
        assert order == sorted(order)


def test_the_detail_heading_has_the_spacing_of_a_heading_in_the_vertical_flow(
    open_page,
):
    with open_page("", "lang=en", name="incidents-detail-overview") as overview:
        reference = overview.evaluate(HEADING_BOX, "[data-testid='stMain'] h2")
    with open_page(INCIDENTS_PATH, "lang=en", name="incidents-detail-spacing") as page:
        heading = page.get_by_role("heading", name=HEADING)
        choose_line(page, FIRST_LINE, lambda: expect(heading).to_be_attached())
        assert page.evaluate(HEADING_BOX, DETAIL_HEADING) == reference


def test_the_html_of_the_frame_moves_a_page_that_has_no_detail_not_at_all(
    browser: Browser,
):
    page = browser.new_page()
    try:
        events = watch(page)
        page.set_content(
            "<div style='height:5000px'></div>" + page_incidents.scroll_html(1)
        )
        page.wait_for_timeout(500)
        assert page.evaluate("window.scrollY") == 0
        assert events == []
    finally:
        page.close()
