"""The contrast of the colours, the font files and the error display of `.streamlit/config.toml`."""

import tomllib

import pytest
from colour_helpers import blend, contrast
from conftest import ROOT

CONFIG = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
THEME = CONFIG["theme"]
FONTS = ROOT / "src" / "static" / "fonts"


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


def test_an_error_of_a_page_shows_its_type_and_not_its_message_or_its_stack():
    assert CONFIG["client"]["showErrorDetails"] == "type"
