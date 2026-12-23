"""A swipe over a chart at the phone width scrolls the page and leaves the chart as it was."""

import pytest
from checks import CHART_SELECTOR, SCROLL_SELECTOR
from pages import page_paths
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

SWIPE_PX = 200
"""The length of a swipe, in CSS pixels."""

STEPS = 10
"""The `touchMove` events of one swipe."""

MIN_ROOM_PX = 100
"""The least page height under a chart, so that a swipe up has room to scroll."""

SETTLE_MS = 15_000
"""The longest wait for a page to scroll or a map to pan after a swipe."""

PANNING_CHARTS = {"map": [0]}
"""The charts that a swipe pans, by page path and position: the points map."""

VIEW = """(chart) => {
    const gd = chart.querySelector('.js-plotly-plot');
    const layout = gd._fullLayout;
    const view = {};
    for (const key of Object.keys(layout)) {
        if (/^[xy]axis\\d*$/.test(key)) view[key] = layout[key].range;
        if (/^geo\\d*$/.test(key)) {
            const projection = layout[key]._subplot.projection;
            view[key] = {scale: projection.scale(), translate: projection.translate()};
        }
        if (/^map\\d*$/.test(key)) {
            const map = layout[key]._subplot.map;
            view[key] = {center: map.getCenter(), zoom: map.getZoom()};
        }
    }
    return view;
}"""

CENTRE_IN_VIEW = """([chart, scroll]) => {
    chart.scrollIntoView({block: 'center'});
    const box = chart.getBoundingClientRect();
    const main = document.querySelector(scroll);
    return {
        x: box.left + box.width / 2,
        y: box.top + box.height / 2,
        room: main.scrollHeight - main.clientHeight - main.scrollTop,
    };
}"""

SCROLL_TOP = f"() => document.querySelector('{SCROLL_SELECTOR}').scrollTop"


def swipe_up(page: Page, x: float, y: float) -> None:
    """Send a touch swipe up from a point, through the DevTools Protocol."""
    session = page.context.new_cdp_session(page)
    try:
        session.send(
            "Input.dispatchTouchEvent",
            {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]},
        )
        for step in range(1, STEPS + 1):
            moved = y - SWIPE_PX * step / STEPS
            session.send(
                "Input.dispatchTouchEvent",
                {"type": "touchMove", "touchPoints": [{"x": x, "y": moved}]},
            )
        session.send(
            "Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}
        )
    finally:
        session.detach()


def wait_or_fail(page: Page, message: str, script: str, arg: object) -> None:
    """Wait for a script to be true after a swipe, else fail with the message."""
    try:
        page.wait_for_function(script, arg=arg, timeout=SETTLE_MS)
    except PlaywrightError:
        pytest.fail(message)


@pytest.mark.parametrize("path", page_paths(), ids=lambda path: path or "overview")
def test_a_swipe_over_a_chart_scrolls_the_page_and_keeps_the_chart(open_page, path):
    name = f"touch-{path or 'overview'}"

    with open_page(path, name=name, width="phone") as page:
        charts = page.locator(CHART_SELECTOR)
        for index in range(charts.count()):
            chart = charts.nth(index).element_handle()
            start = page.evaluate(CENTRE_IN_VIEW, [chart, SCROLL_SELECTOR])
            assert start["room"] >= MIN_ROOM_PX, (
                f"{name} chart {index}: no room to scroll"
            )
            top = page.evaluate(SCROLL_TOP)
            view = page.evaluate(VIEW, chart)
            assert view and all(view.values()), (
                f"{name} chart {index}: no filled axis, geo or map view to compare"
            )

            swipe_up(page, start["x"], start["y"])

            if index in PANNING_CHARTS.get(path, []):
                wait_or_fail(
                    page,
                    f"{name} chart {index}: the map did not pan",
                    "([chart, view, key]) => JSON.stringify("
                    f"({VIEW})(chart)[key]) !== JSON.stringify(view[key])",
                    [chart, view, "map"],
                )
            else:
                wait_or_fail(
                    page,
                    f"{name} chart {index}: the page did not scroll",
                    f"(top) => ({SCROLL_TOP})() > top + 50",
                    top,
                )
                assert page.evaluate(VIEW, chart) == view, (
                    f"{name} chart {index}: the view moved"
                )
