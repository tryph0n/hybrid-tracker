"""The contrast of the colours and the font files of `.streamlit/config.toml`."""

import tomllib
import xml.etree.ElementTree as ET

import pytest
from colour_helpers import contrast
from conftest import ROOT

from tracker.display.colours import blend
from tracker.paths import STATIC_DIR

CONFIG = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
THEME = CONFIG["theme"]
FONTS = STATIC_DIR / "fonts"


@pytest.fixture(params=["light", "dark"])
def palette(request):
    """The colours of one theme, with its sidebar table."""
    colours = THEME[request.param]
    return colours, colours["sidebar"]


def test_each_text_pair_reaches_4_5_to_1_and_each_border_3_to_1(palette):
    colours, sidebar = palette
    page = colours["backgroundColor"]
    widgets = colours["secondaryBackgroundColor"]
    text = colours["textColor"]
    checks = []
    for border, fills in (
        (colours["borderColor"], (page, widgets)),
        (
            sidebar["borderColor"],
            (sidebar["backgroundColor"], sidebar["secondaryBackgroundColor"]),
        ),
    ):
        for below in fills:
            checks += [
                (f"text on {below}", contrast(text, below), 4.5),
                (
                    f"caption on {below}",
                    contrast(blend(text, below, 0.6), below),
                    4.5,
                ),
                (f"link on {below}", contrast(colours["linkColor"], below), 4.5),
                (f"border on {below}", contrast(border, below), 3.0),
            ]
    checks += [
        ("red text on page", contrast(colours["redTextColor"], page), 4.5),
        (
            "red text on sidebar",
            contrast(colours["redTextColor"], sidebar["backgroundColor"]),
            4.5,
        ),
        (
            "blue text on blue fill",
            contrast(colours["blueTextColor"], colours["blueBackgroundColor"]),
            4.5,
        ),
        ("white on primary", contrast("#FFFFFF", colours["primaryColor"]), 4.5),
        ("primary on page", contrast(colours["primaryColor"], page), 3.0),
    ]
    too_low = [(name, ratio) for name, ratio, floor in checks if ratio < floor]
    assert too_low == []


def test_each_font_face_is_a_file_of_the_static_font_folder():
    faces = THEME["fontFaces"]
    assert len(faces) == 2
    for face in faces:
        assert not face["url"].startswith("http")
        assert face["url"].startswith("app/static/fonts/")
        assert (FONTS / face["url"].removeprefix("app/static/fonts/")).is_file()


def test_the_logo_is_letter_paths_in_the_colour_of_the_favicon_that_reads_on_each_background(
    palette,
):
    colours, sidebar = palette
    svg = "{http://www.w3.org/2000/svg}"
    logo = ET.parse(STATIC_DIR / "logo.svg").getroot()
    square = ET.parse(STATIC_DIR / "favicon.svg").getroot().find(f"{svg}rect")
    fill = square.get("fill")

    assert {element.tag for element in logo.iter()} == {f"{svg}svg", f"{svg}path"}
    assert {path.get("fill") for path in logo.iter(f"{svg}path")} == {fill}
    assert not any(element.get("style") for element in logo.iter())
    assert (
        min(
            contrast(fill, colours["backgroundColor"]),
            contrast(fill, sidebar["backgroundColor"]),
        )
        >= 3.0
    )
