"""The style sheet of the front page: the design values of the config in a light and a dark set, and the contrast of each pair."""

import re

import pytest
from colour_helpers import contrast

from tracker.display import site
from tracker.display.design import (
    CONTENT_WIDTH,
    WHITE,
    shared_design,
    theme_colours,
)

DARK_BLOCK = re.compile(r"@media \(prefers-color-scheme: dark\)\{:root\{([^{}]*)\}\}")
ROOT_BLOCK = re.compile(r":root\{([^{}]*)\}")
TEXT_RATIO = 4.5
OUTLINE_RATIO = 3.0


def declarations(block):
    """The `name: value` pairs of the body of a rule."""
    pairs = (item.split(":", 1) for item in block.split(";") if item.strip())
    return {name.strip(): value.strip() for name, value in pairs}


def split_sheet(css):
    """The light variables, the dark variables and the plain rules (selector to declarations) of the sheet."""
    (dark,) = DARK_BLOCK.findall(css)
    without_dark = DARK_BLOCK.sub("", css)
    (light,) = ROOT_BLOCK.findall(without_dark)
    plain = ROOT_BLOCK.sub("", without_dark)
    rules = {
        selector.strip(): declarations(body)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", plain)
        if not selector.strip().startswith("@font-face")
    }
    return declarations(light), declarations(dark), rules, plain


@pytest.fixture
def sheet():
    return split_sheet(site.style_sheet())


def resolve(value, variables):
    """The colour of a `var(--name)` value."""
    return variables[re.fullmatch(r"var\(--([a-z-]+)\)", value).group(1)]


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_each_theme_set_holds_the_colours_of_the_config_and_the_white_of_the_button(
    sheet, dark
):
    light, dark_set, _, _ = sheet
    colours = theme_colours(dark)

    assert {
        name: value.lower()
        for name, value in (dark_set if dark else light).items()
        if name.startswith("--")
    } == {
        "--page": colours.page.lower(),
        "--text": colours.text.lower(),
        "--border": colours.border.lower(),
        "--primary": colours.primary.lower(),
        "--link": colours.link.lower(),
        "--button-text": WHITE.lower(),
    }


def test_the_rules_hold_no_colour_literal_and_the_page_follows_the_system_setting(
    sheet,
):
    css = site.style_sheet()
    _, _, rules, plain = sheet

    assert "color-scheme:light dark" in css
    assert css.count("@media") == 1
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", plain)
    assert rules["body"]["background"] == "var(--page)"
    assert rules["a"]["color"] == "var(--link)"


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_each_text_reaches_4_5_and_each_border_and_outline_reaches_3_on_its_background(
    sheet, dark
):
    light, dark_set, rules, _ = sheet
    variables = {
        name.removeprefix("--"): value
        for name, value in (dark_set if dark else light).items()
    }
    page = resolve(rules["body"]["background"], variables)
    button = rules[".button"]
    outline = rules["a:focus-visible,button:focus-visible,.modebar-btn:focus-visible"]
    outline_colour = outline["outline"].removeprefix("2px solid ")
    border_colour = rules["section,.figures li"]["border"].removeprefix("1px solid ")

    assert contrast(resolve(rules["body"]["color"], variables), page) >= TEXT_RATIO
    assert contrast(resolve(rules["a"]["color"], variables), page) >= TEXT_RATIO
    assert (
        contrast(
            resolve(button["color"], variables),
            resolve(button["background"], variables),
        )
        >= TEXT_RATIO
    )
    assert contrast(resolve(border_colour, variables), page) >= OUTLINE_RATIO
    assert contrast(resolve(outline_colour, variables), page) >= OUTLINE_RATIO
    assert outline["outline-offset"] == "2px"


def test_the_sheet_holds_the_heading_sizes_the_figure_size_the_width_and_the_fonts_of_the_config(
    sheet,
):
    shared = shared_design()
    _, _, rules, _ = sheet

    for level, size in enumerate(shared.heading_sizes, start=1):
        assert rules[f"h{level}"]["font-size"] == size
    assert rules[".figures .value"]["font-size"] == shared.metric_value_size
    assert rules["main"]["max-width"] == f"{CONTENT_WIDTH}px"
    assert rules["body"]["font-family"] == shared.font
    assert rules["h1,h2,h3,h4,h5,h6"]["font-family"] == shared.heading_font
