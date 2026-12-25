"""The style sheet of the front page: the design values of the config in a light and a dark set, and the contrast of each pair."""

import re

import pytest
from colour_helpers import contrast

from tracker.display import site
from tracker.display.design import (
    CAPTION_OPACITY,
    CHIP_TINT,
    CONTENT_WIDTH,
    PRIMARY_TINT,
    WHITE,
    blend,
    shared_design,
    theme_colours,
)

DARK_BLOCK = re.compile(
    r'@media \(prefers-color-scheme: dark\)\{:root:not\(\[data-theme="light"\]\)\{([^{}]*)\}\}'
)
CHOSEN_DARK_BLOCK = re.compile(r':root\[data-theme="dark"\]\{([^{}]*)\}')
CHOSEN_LIGHT_BLOCK = re.compile(r':root\[data-theme="light"\]\{([^{}]*)\}')
ROOT_BLOCK = re.compile(r":root\{([^{}]*)\}")
FOCUS_RULE = "a:focus-visible,button:focus-visible,select:focus-visible,.modebar-btn:focus-visible"
TEXT_RATIO = 4.5
OUTLINE_RATIO = 3.0


def declarations(block):
    """The `name: value` pairs of the body of a rule."""
    pairs = (item.split(":", 1) for item in block.split(";") if item.strip())
    return {name.strip(): value.strip() for name, value in pairs}


def split_sheet(css):
    """The light variables, the dark variables and the plain rules (selector to declarations) of the sheet.

    The dark variables are those of the system setting, in the `@media` rule. The
    rules of a chosen theme (`data-theme`) are removed from the plain rules; the
    tests read them with `CHOSEN_DARK_BLOCK` and `CHOSEN_LIGHT_BLOCK`.
    """
    (dark,) = DARK_BLOCK.findall(css)
    without_themes = CHOSEN_LIGHT_BLOCK.sub(
        "", CHOSEN_DARK_BLOCK.sub("", DARK_BLOCK.sub("", css))
    )
    (light,) = ROOT_BLOCK.findall(without_themes)
    plain = ROOT_BLOCK.sub("", without_themes)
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
def test_each_theme_set_holds_the_colours_of_the_config_the_white_of_the_button_and_the_named_mixes(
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
        "--band": colours.sidebar.lower(),
        "--accent": (colours.link if dark else colours.primary).lower(),
        "--tint": blend(colours.primary, colours.sidebar, PRIMARY_TINT),
        "--caption": blend(colours.text, colours.page, CAPTION_OPACITY),
        "--chip": blend(colours.text, colours.page, CHIP_TINT),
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


def test_a_chosen_theme_gives_its_colours_and_its_color_scheme_whatever_the_system_setting(
    sheet,
):
    css = site.style_sheet()
    _, dark_set, _, _ = sheet
    (chosen_dark,) = CHOSEN_DARK_BLOCK.findall(css)
    (chosen_light,) = CHOSEN_LIGHT_BLOCK.findall(css)

    assert declarations(chosen_dark) == {"color-scheme": "dark", **dark_set}
    assert declarations(chosen_light) == {"color-scheme": "light"}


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
    outline = rules[FOCUS_RULE]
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


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_band_the_current_language_the_caption_and_the_chip_reach_the_ratios(
    sheet, dark
):
    light, dark_set, rules, _ = sheet
    variables = {
        name.removeprefix("--"): value
        for name, value in (dark_set if dark else light).items()
    }
    page = resolve(rules["body"]["background"], variables)
    band = resolve(rules[".band"]["background"], variables)
    current = rules[".languages .current"]
    chip = rules[".chip"]
    outline = rules[FOCUS_RULE]

    assert contrast(resolve(rules["body"]["color"], variables), band) >= TEXT_RATIO
    assert contrast(resolve(rules["a"]["color"], variables), band) >= TEXT_RATIO
    assert (
        contrast(
            resolve(current["color"], variables),
            resolve(current["background"], variables),
        )
        >= TEXT_RATIO
    )
    assert contrast(resolve(rules[".caption"]["color"], variables), page) >= TEXT_RATIO
    assert (
        contrast(
            resolve(chip["color"], variables), resolve(chip["background"], variables)
        )
        >= TEXT_RATIO
    )
    outline_colour = resolve(outline["outline"].removeprefix("2px solid "), variables)
    assert contrast(outline_colour, band) >= OUTLINE_RATIO


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_control_of_the_theme_reaches_the_ratios_on_the_band_and_has_the_focus_outline_and_shows_only_with_the_script(
    sheet, dark
):
    light, dark_set, rules, _ = sheet
    variables = {
        name.removeprefix("--"): value
        for name, value in (dark_set if dark else light).items()
    }
    band = resolve(rules[".band"]["background"], variables)
    select = rules[".theme-control select"]
    border = resolve(select["border"].removeprefix("1px solid "), variables)

    assert resolve(select["background"], variables) == band
    assert contrast(resolve(select["color"], variables), band) >= TEXT_RATIO
    assert (
        contrast(resolve(rules[".theme-control"]["color"], variables), band)
        >= TEXT_RATIO
    )
    assert contrast(border, band) >= OUTLINE_RATIO
    assert rules[FOCUS_RULE]["outline"] == "2px solid var(--link)"
    assert rules[FOCUS_RULE]["outline-offset"] == "2px"
    assert rules[".theme-control"]["display"] == "none"
    assert rules[":root[data-theme-script] .theme-control"]["display"] == "flex"


def test_the_mix_of_two_colours_at_an_opacity_is_rounded_per_channel():
    assert blend("#000000", "#ffffff", 0.5) == "#808080"
    assert blend("#ff0000", "#0000ff", 0.25) == "#4000bf"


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
