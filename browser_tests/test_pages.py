"""Each page of the built app, in each language, theme and width."""

import re

import pytest
from conftest import LANGUAGES, THEMES, WIDTHS
from pages import page_paths


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("path", page_paths(), ids=lambda path: path or "overview")
def test_the_page_is_whole(open_page, path, language, theme, width):
    name = f"{path or 'overview'}-{language}-{theme}-{width}"

    with open_page(path, f"lang={language}", name=name, theme=theme, width=width):
        pass


def test_the_weekly_timeline_reads_day_month_in_french_and_the_hover_adds_the_year(
    open_page,
):
    with open_page("", "lang=fr&period=30d", name="timeline-dates-fr") as page:
        chart = page.locator(".js-plotly-plot").first
        labels = chart.locator(".xtick text").all_text_contents()
        chart.scroll_into_view_if_needed()
        box = chart.locator(".barlayer .point path").first.bounding_box()
        assert box is not None
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        chart.locator(".hoverlayer .hovertext text").first.wait_for()
        hover = chart.locator(".hoverlayer .hovertext text").first.text_content()

    assert labels
    assert all(re.match(r"^\d{1,2} [^\d\s]+(2026|2027)?$", label) for label in labels)
    assert re.match(r"^\d{1,2} [^\d\s]+ 20\d\d, ", hover)
