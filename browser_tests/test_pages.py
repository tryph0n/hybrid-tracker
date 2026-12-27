"""Each page of the built app, in each language, theme and width."""

import re

import pytest
from checks import colour_of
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


@pytest.mark.parametrize(
    ("period", "label_form", "hover_form"),
    [
        ("30d", r"^\d{1,2} [^\d\s]+(20\d\d)?$", r"^\d{1,2} [^\d\s]+ 20\d\d, "),
        ("12m", r"^[^\d\s]+(20\d\d)?$", r"^[^\d\s]+ 20\d\d, "),
    ],
    ids=["weekly", "monthly"],
)
def test_the_labels_of_a_french_timeline_name_its_bars_and_the_hover_adds_the_year(
    open_page, period, label_form, hover_form
):
    name = f"timeline-dates-fr-{period}"

    with open_page("", f"lang=fr&period={period}", name=name) as page:
        chart = page.locator(".js-plotly-plot").first
        labels = chart.locator(".xtick text").all_text_contents()
        chart.scroll_into_view_if_needed()
        box = chart.locator(".barlayer .point path").first.bounding_box()
        assert box is not None
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        chart.locator(".hoverlayer .hovertext text").first.wait_for()
        hover = chart.locator(".hoverlayer .hovertext text").first.text_content()

    assert labels
    assert all(re.match(label_form, label) for label in labels)
    assert re.match(hover_form, hover)


TOTALS_FILL = """(expected) => {
    const texts = [...document.querySelectorAll('.js-plotly-plot .barlayer text.bartext')];
    return texts.length > 0 && texts.every(
        (text) => getComputedStyle(text).fill === expected
    );
}"""
"""True when every total at the end of a bar has the colour `expected`."""

THEME_CHANGE_MS = 10_000
"""The wait for the totals to take the colour of the new theme."""


@pytest.mark.parametrize(("start", "other"), [("light", "dark"), ("dark", "light")])
def test_the_totals_of_the_bars_follow_a_change_of_theme_with_no_new_run(
    open_page, start, other
):
    with open_page("map", name=f"totals-{start}-to-{other}", theme=start) as page:
        page.wait_for_function(
            TOTALS_FILL, arg=colour_of(start, "textColor"), timeout=THEME_CHANGE_MS
        )

        page.emulate_media(color_scheme=other)

        page.wait_for_function(
            TOTALS_FILL, arg=colour_of(other, "textColor"), timeout=THEME_CHANGE_MS
        )
