"""The link to a section of a page: where the page is when the load ends.

The files that draw the tables are held until the page is on the section, then
released. The tables then grow above the heading in each run, so no result depends
on the speed of the machine. The scroll anchoring of the browser is off: it hides a
part of the growth, and not in each load.
"""

import re
from collections.abc import Callable, Iterator

import pytest
from checks import SCROLL_SELECTOR, SETTLED, watch
from playwright.sync_api import Browser, Page, Route

WINDOW = {"width": 1366, "height": 900}
TABLE_FILES = re.compile(r"/static/js/(Table|DataFrame)\.")
"""The files of Streamlit that draw a table."""
SCRIPT_FILES = re.compile(r"/static/js/Html\.")
"""The file of Streamlit that runs the script of `src/app/section_links.py`."""

SECTION = "known-limits"
"""A section of the Data page below several tables, far from the end of the page."""

NO_ANCHORING = """addEventListener('DOMContentLoaded', () => {
    const style = document.createElement('style');
    style.textContent = '* { overflow-anchor: none !important }';
    document.head.append(style);
})"""

HEADING_TOP = "(id) => document.getElementById(id)?.getBoundingClientRect().top"
AT_THE_TOP = f"""(id) => {{
    const top = ({HEADING_TOP})(id);
    return top >= 0 && top <= 150;
}}"""
SCRIPT_RAN = "() => window.sectionLinkDone === true"
SCROLLED = f"() => document.querySelector('{SCROLL_SELECTOR}').scrollTop"
STILL = f"""() => {{
    const main = document.querySelector('{SCROLL_SELECTOR}');
    const now = `${{main.scrollTop}} of ${{main.scrollHeight}}`;
    const before = window.placeBefore;
    window.placeBefore = now;
    return now === before;
}}"""
"""Whether the page has the place and the height of the last call."""


class Held:
    """The requests for the files that match a pattern, held until `release`."""

    def __init__(self, page: Page, files: re.Pattern[str]) -> None:
        """Hold each request of the page for one of the files."""
        self.routes: list[Route] = []
        self.released = False
        page.route(files, self.hold)

    def hold(self, route: Route) -> None:
        """Keep a request, or let it go when the files are released."""
        if self.released:
            route.continue_()
        else:
            self.routes.append(route)

    def release(self) -> None:
        """Let the held requests go: a pattern that no file matches is an error."""
        assert self.routes, "the page asked for no file of the pattern"
        self.released = True
        for route in self.routes:
            route.continue_()


@pytest.fixture
def new_page(browser: Browser) -> Iterator[Page]:
    """Give an empty page with no scroll anchoring, in the window of the tests."""
    context = browser.new_context(viewport=WINDOW)
    page = context.new_page()
    page.add_init_script(NO_ANCHORING)
    yield page
    context.close()


def wait_until_still(page: Page, timeout_ms: int) -> None:
    """Wait until the page is settled and has the same place in two reads."""
    page.wait_for_function(SETTLED, timeout=timeout_ms)
    page.wait_for_function(STILL, polling=500, timeout=timeout_ms)


def test_a_link_to_a_section_ends_on_it_when_the_tables_above_come_late(
    new_page, app_url, check_timeout_ms
):
    tables = Held(new_page, TABLE_FILES)
    new_page.goto(f"{app_url}/data#{SECTION}")
    new_page.wait_for_function(AT_THE_TOP, arg=SECTION, timeout=check_timeout_ms)
    before = new_page.evaluate(SCROLLED)

    tables.release()
    wait_until_still(new_page, check_timeout_ms)

    assert 0 <= new_page.evaluate(HEADING_TOP, SECTION) <= 150
    assert new_page.evaluate(SCROLLED) > before + 150, "no table grew above"


def turn_the_wheel(page: Page) -> None:
    page.mouse.move(700, 450)
    page.mouse.wheel(0, 1200)
    page.wait_for_function(f"() => ({HEADING_TOP})('{SECTION}') < 0")


def drag_the_scroll_bar(page: Page) -> None:
    """Scroll with no event but `scroll`, as the scroll bar does."""
    page.evaluate(
        f"""() => new Promise((done) => {{
            const main = document.querySelector('{SCROLL_SELECTOR}');
            main.addEventListener('scroll', done, {{once: true}});
            main.scrollBy(0, -300);
        }}).then(() => null)"""
    )


def press_a_key(page: Page) -> None:
    page.keyboard.press("Shift")


def click_beside_the_text(page: Page) -> None:
    page.mouse.click(1330, 450)


@pytest.mark.parametrize(
    ("act", "before_the_script"),
    [
        pytest.param(turn_the_wheel, False, id="wheel"),
        pytest.param(press_a_key, False, id="key"),
        pytest.param(click_beside_the_text, False, id="click"),
        pytest.param(drag_the_scroll_bar, False, id="scroll-bar"),
        pytest.param(press_a_key, True, id="key-before-the-script"),
        pytest.param(turn_the_wheel, True, id="wheel-before-the-script"),
    ],
)
def test_the_page_does_not_move_a_reader_who_acts_during_the_load(
    new_page,
    app_url,
    check_timeout_ms,
    act: Callable[[Page], None],
    before_the_script: bool,
):
    tables = Held(new_page, TABLE_FILES)
    script = Held(new_page, SCRIPT_FILES)
    new_page.goto(f"{app_url}/data#{SECTION}")
    # Before the script, the heading can be lower: Streamlit scrolls while the text
    # below it is missing.
    new_page.wait_for_function(HEADING_TOP, arg=SECTION, timeout=check_timeout_ms)
    if not before_the_script:
        script.release()
        new_page.wait_for_function(AT_THE_TOP, arg=SECTION, timeout=check_timeout_ms)
    new_page.wait_for_function(STILL, polling=500, timeout=check_timeout_ms)
    act(new_page)
    left = new_page.evaluate(SCROLLED)
    if before_the_script:
        script.release()
        new_page.wait_for_function(SCRIPT_RAN, timeout=check_timeout_ms)

    tables.release()
    wait_until_still(new_page, check_timeout_ms)

    assert new_page.evaluate(SCROLLED) == left


def test_an_unknown_section_opens_the_page_at_its_top_with_no_script_error(
    new_page, app_url, check_timeout_ms
):
    events = watch(new_page)
    new_page.goto(f"{app_url}/data#no-such-section")

    wait_until_still(new_page, check_timeout_ms)

    assert new_page.evaluate(SCROLLED) == 0
    assert [event for event in events if event.startswith("page error")] == []


def test_an_act_before_the_section_is_drawn_takes_the_anchor_out_of_the_address(
    new_page, app_url, check_timeout_ms
):
    """Streamlit scrolls to a heading that it draws while the address names it."""
    new_page.goto(f"{app_url}/data?period=30d#no-such-section")
    wait_until_still(new_page, check_timeout_ms)

    click_beside_the_text(new_page)

    assert new_page.evaluate("location.pathname + location.search + location.hash") == (
        "/data?period=30d"
    )
