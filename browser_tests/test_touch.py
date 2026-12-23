"""A swipe over a chart at the phone width scrolls the page and leaves the chart as it was."""

import pytest
from checks import SCROLL_SELECTOR
from pages import page_paths
from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from probe import CHART_SELECTOR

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

CHART_AT = f"""(index) => document.querySelectorAll('{CHART_SELECTOR}')[index]"""
"""Find a chart by its position at each call: a Streamlit rerun replaces the element,
and a handle kept from before the rerun holds a chart that no longer shows."""

VIEW = (
    """(index) => {
    const chart = ("""
    + CHART_AT
    + """)(index);
    const gd = chart && chart.querySelector('.js-plotly-plot');
    if (!gd || !gd._fullLayout) return null;
    const layout = gd._fullLayout;
    const view = {};
    for (const key of Object.keys(layout)) {
        if (/^[xy]axis\\d*$/.test(key)) view[key] = layout[key].range;
        if (/^geo\\d*$/.test(key)) {
            const projection = layout[key]._subplot && layout[key]._subplot.projection;
            if (!projection) return null;
            view[key] = {scale: projection.scale(), translate: projection.translate()};
        }
        if (/^map\\d*$/.test(key)) {
            const map = layout[key]._subplot && layout[key]._subplot.map;
            if (!map) return null;
            view[key] = {center: map.getCenter(), zoom: map.getZoom()};
        }
    }
    return view;
}"""
)

CENTRE_IN_VIEW = (
    """([index, scroll]) => {
    const chart = ("""
    + CHART_AT
    + """)(index);
    chart.scrollIntoView({block: 'center'});
    const box = chart.getBoundingClientRect();
    const main = document.querySelector(scroll);
    return {
        x: box.left + box.width / 2,
        y: box.top + box.height / 2,
        room: main.scrollHeight - main.clientHeight - main.scrollTop,
    };
}"""
)

MAP_READY = (
    """(index) => {
    const chart = ("""
    + CHART_AT
    + """)(index);
    const gd = chart && chart.querySelector('.js-plotly-plot');
    const sub = gd && gd._fullLayout && gd._fullLayout.map && gd._fullLayout.map._subplot;
    const map = sub && sub.map;
    return !!map && map.loaded() && map.dragPan.isEnabled();
}"""
)
"""True when the map has loaded its style and tiles and lets a touch drag it."""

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


def happens(page: Page, script: str, arg: object) -> bool:
    """Say whether a script becomes true within the wait."""
    try:
        page.wait_for_function(script, arg=arg, timeout=SETTLE_MS)
    except PlaywrightTimeout:
        return False
    return True


@pytest.mark.parametrize("path", page_paths(), ids=lambda path: path or "overview")
def test_a_swipe_over_a_chart_scrolls_the_page_and_keeps_the_chart(open_page, path):
    name = f"touch-{path or 'overview'}"

    with open_page(path, name=name, width="phone") as page:
        charts = page.locator(CHART_SELECTOR)
        count = charts.count()
        for index in range(count):
            where = f"{name} chart {index}"
            panning = index in PANNING_CHARTS.get(path, [])
            if panning and not happens(page, MAP_READY, index):
                pytest.fail(f"{where}: the map did not load and enable touch drag")
            start = page.evaluate(CENTRE_IN_VIEW, [index, SCROLL_SELECTOR])
            assert start["room"] >= MIN_ROOM_PX, f"{where}: no room to scroll"
            top = page.evaluate(SCROLL_TOP)
            view = page.evaluate(VIEW, index)
            assert view and all(view.values()), (
                f"{where}: no filled axis, geo or map view to compare"
            )

            swipe_up(page, start["x"], start["y"])
            assert charts.count() == count, f"{where}: the charts of the page changed"

            if panning:
                panned = (
                    "([index, view]) => {"
                    f"const now = ({VIEW})(index);"
                    "return now !== null && JSON.stringify(now) !== JSON.stringify(view);"
                    "}"
                )
                if not happens(page, panned, [index, view]):
                    moved = page.evaluate(SCROLL_TOP) - top
                    pytest.fail(
                        f"{where}: the map did not pan (the page scrolled {moved} px)"
                    )
            else:
                scrolled = f"(top) => ({SCROLL_TOP})() > top + 50"
                if not happens(page, scrolled, top):
                    pytest.fail(f"{where}: the page did not scroll")
                assert page.evaluate(VIEW, index) == view, f"{where}: the view moved"
