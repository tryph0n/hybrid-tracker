"""A chosen line of the Events table moves the page to the detail, with no popup."""

import pytest
from checks import SCROLL_SELECTOR, watch
from conftest import WIDTHS
from playwright.sync_api import Browser, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app import page_events
from tracker.display.pages import EVENTS_PATH

HEADING = "Detail of the incident"
FRAME_TITLE = "Moves the page to the detail of the chosen incident"
SETTLE_MS = 15_000
"""The longest wait for the page to move after a choice."""

HEADER_PX = 35
ROW_PX = 35
SELECTION_BOX_X_PX = 14
"""Where the selection box of a line of `st.dataframe` is: a click on a cell does not
choose the line, a click on this box at the left edge does."""

FIRST_LINE, SECOND_LINE = 2, 4
"""Two lines other than the first one."""

IN_VIEW = (
    """() => {
    const box = document.querySelector('.st-key-"""
    + page_events.DETAIL_KEY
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

DETAIL_HEADING = f".st-key-{page_events.DETAIL_KEY} h2"


def choose_line(page: Page, position: int) -> None:
    """Click the selection box of a line of the table."""
    table = page.locator('[data-testid="stDataFrame"]').first
    table.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    box = table.bounding_box()
    assert box is not None
    page.mouse.click(
        box["x"] + SELECTION_BOX_X_PX,
        box["y"] + HEADER_PX + ROW_PX * position + ROW_PX / 2,
    )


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
        EVENTS_PATH, "lang=en", name=f"events-detail-{width}", width=width
    ) as page:
        choose_line(page, FIRST_LINE)
        page.get_by_role("heading", name=HEADING).wait_for()
        assert moves_into_view(page)
        first = detail_text(page)
        assert page.get_by_role("dialog").count() == 0

        page.evaluate(SCROLL_TO_TOP)
        choose_line(page, SECOND_LINE)
        page.wait_for_function(
            "(text) => document.querySelector('[data-testid=\"stTable\"]')"
            ".innerText !== text",
            arg=first,
            timeout=SETTLE_MS,
        )
        assert moves_into_view(page)
        assert page.get_by_role("dialog").count() == 0


@pytest.mark.parametrize("width", WIDTHS)
def test_the_frame_is_hidden_and_leaves_the_page_where_it_is(open_page, width):
    with open_page(
        EVENTS_PATH, "lang=en", name=f"events-frame-{width}", width=width
    ) as page:
        choose_line(page, FIRST_LINE)
        frame = page.locator(f'iframe[title="{FRAME_TITLE}"]')
        frame.wait_for(state="attached")
        assert frame.get_attribute("tabindex") == "-1"
        assert frame.bounding_box()["height"] <= 1
        assert moves_into_view(page)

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
                + '.st-key-events_detail, .st-key-download_cc_by')]
                .map((e) => e.getBoundingClientRect().top + window.scrollY)"""
        )
        assert order == sorted(order)


def test_the_detail_heading_has_the_spacing_of_a_heading_in_the_vertical_flow(
    open_page,
):
    with open_page("", "lang=en", name="events-detail-overview") as overview:
        reference = overview.evaluate(HEADING_BOX, "[data-testid='stMain'] h2")
    with open_page(EVENTS_PATH, "lang=en", name="events-detail-spacing") as page:
        choose_line(page, FIRST_LINE)
        page.get_by_role("heading", name=HEADING).wait_for()
        assert page.evaluate(HEADING_BOX, DETAIL_HEADING) == reference


def test_the_html_of_the_frame_moves_a_page_that_has_no_detail_not_at_all(
    browser: Browser,
):
    page = browser.new_page()
    try:
        events = watch(page)
        page.set_content(
            "<div style='height:5000px'></div>" + page_events.scroll_html(1)
        )
        page.wait_for_timeout(500)
        assert page.evaluate("window.scrollY") == 0
        assert events == []
    finally:
        page.close()
