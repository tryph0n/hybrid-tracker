"""The charts of `st.plotly_chart` print whole, in a real browser (issue #880).

The tests run on small apps, so no data and no network are needed. The window is wider
than the paper: without the script of `src/app/print_charts.py`, Chromium cuts each chart
at the right edge.
"""

from collections.abc import Callable, Iterator

import pypdfium2
import pytest
from PIL import Image
from plain_map import HOVER
from playwright.sync_api import Browser, Page, expect
from print_charts_colours import FIRST, LAST

from app.print_charts import LAYERS

pytestmark = pytest.mark.xdist_group("checks")  # one worker: see `free_port`

WINDOW = {"width": 1600, "height": 900}
PAPER = {"width": "400px", "height": "1000px"}
"""A paper narrower than the window, where the chart must shrink."""

LAYER_SIZES = f"""() => [...document.querySelectorAll('{LAYERS}')].map((layer) => {{
    const {{width, height}} = layer.getBoundingClientRect();
    return [Math.round(width), Math.round(height)];
}})"""
VIEW_BOXES = f"""() => [...document.querySelectorAll('{LAYERS}')]
    .map((layer) => layer.getAttribute('viewBox'))"""
BEFORE_PRINT = "() => window.dispatchEvent(new Event('beforeprint'))"
AFTER_PRINT = "() => window.dispatchEvent(new Event('afterprint'))"


def rgb(colour: str) -> tuple[int, ...]:
    """The three values of a colour written `#rrggbb`."""
    return tuple(int(colour[start : start + 2], 16) for start in (1, 3, 5))


@pytest.fixture(scope="module")
def address(serve) -> str:
    """The address of the app with a chart."""
    return serve("print_charts_app.py")


@pytest.fixture
def page(browser: Browser, address: str) -> Iterator[Page]:
    """The page of the chart, drawn."""
    context = browser.new_context(viewport=WINDOW)
    page = context.new_page()
    page.goto(address)
    expect(page.locator(LAYERS).first).to_be_attached(timeout=20_000)
    yield page
    context.close()


def printed(page: Page) -> Image.Image:
    """The first sheet of the page on paper, as a picture."""
    paper = page.pdf(print_background=True, **PAPER)
    return pypdfium2.PdfDocument(paper)[0].render(scale=1).to_pil().convert("RGB")


def count_of(picture: Image.Image, colour: str) -> int:
    """The number of pixels that have exactly this colour."""
    colours = picture.getcolors(picture.width * picture.height) or []
    return sum(count for count, found in colours if found == rgb(colour))


def test_a_chart_wider_than_the_paper_prints_with_its_last_bar(page):
    sheet = printed(page)

    assert count_of(sheet, FIRST) > 100
    assert count_of(sheet, LAST) > 100


def test_two_events_before_a_print_give_the_paper_of_one(page):
    one = printed(page)
    page.evaluate(BEFORE_PRINT)
    two = printed(page)

    assert one.tobytes() == two.tobytes()


def test_after_a_print_the_charts_have_their_size_and_their_tooltip(page):
    sizes = page.evaluate(LAYER_SIZES)
    assert sizes

    printed(page)
    page.evaluate(BEFORE_PRINT)
    page.evaluate(BEFORE_PRINT)
    assert all(page.evaluate(VIEW_BOXES))
    page.evaluate(AFTER_PRINT)

    assert page.evaluate(VIEW_BOXES) == [None] * len(sizes)
    assert page.evaluate(LAYER_SIZES) == sizes
    page.locator(".js-plotly-plot .barlayer .point path").last.hover(force=True)
    page.wait_for_function(f"() => ({HOVER})().includes('6')")


def test_a_page_with_no_chart_prints_with_no_error(
    browser: Browser, serve: Callable[[str], str]
):
    context = browser.new_context(viewport=WINDOW)
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(serve("print_no_chart_app.py"))
    expect(page.get_by_role("heading", name="A page with no chart")).to_be_visible()
    page.wait_for_function("() => window.printChartsDone === true")

    page.evaluate(BEFORE_PRINT)
    page.evaluate(AFTER_PRINT)

    assert errors == []
    context.close()
