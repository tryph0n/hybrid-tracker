"""The levels, the mark and the look of the GNSS layer."""

import json

import pytest
from colour_helpers import contrast, land_colour, sea_colour

from tracker.display.basemap import basemap
from tracker.display.design import blend
from tracker.display.gnss_look import (
    BOUNDS,
    DARK,
    LIGHT,
    THRESHOLD,
    Bounds,
    cell_class,
    look,
    rgba,
)
from tracker.paths import STATIC_DIR


@pytest.mark.parametrize(
    ("low", "total", "expected"),
    [
        (0, 3, ("low", True)),
        (0, 11, ("low", False)),
        (1, 51, ("low", False)),
        (1, 50, ("medium", False)),
        (9, 101, ("medium", False)),
        (10, 100, ("high", False)),
        (1, 10, ("high", True)),
        (1, 11, ("medium", False)),
    ],
    ids=[
        "none_low_few",
        "none_low_many",
        "just_under_medium_bound",
        "at_medium_bound",
        "just_under_high_bound",
        "at_high_bound",
        "one_in_threshold_is_high_marked",
        "threshold_plus_one_is_unmarked",
    ],
)
def test_a_cell_gets_its_level_and_mark_from_its_two_counts(low, total, expected):
    assert cell_class(low, total) == expected


def test_the_threshold_follows_the_high_bound():
    assert THRESHOLD == 10
    assert Bounds(medium=1, high=5).threshold == 20


@pytest.mark.parametrize(
    "bounds", [BOUNDS, Bounds(medium=1, high=5)], ids=["real", "high_5"]
)
def test_no_cell_at_or_under_the_threshold_is_medium(bounds):
    levels = {
        cell_class(low, total, bounds)[0]
        for total in range(1, bounds.threshold + 1)
        for low in range(total + 1)
    }

    assert levels == {"low", "high"}


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("language", ["en", "fr"])
def test_the_mark_outline_keeps_3_to_1_against_the_low_and_high_fills_and_the_basemap(
    dark, language
):
    style_file = basemap(dark, language).style_file
    land, sea = land_colour(style_file), sea_colour(style_file)
    shown = look(dark)
    mark = shown.mark.color

    fills = [
        blend(shown.fills[level], ground, shown.alpha)
        for level in ("low", "high")
        for ground in (land, sea)
    ]

    assert min(contrast(mark, colour) for colour in [*fills, land, sea]) >= 3


@pytest.mark.parametrize("language", ["en", "fr"])
def test_the_light_outline_of_a_cell_with_no_mark_keeps_3_to_1_against_the_land_and_the_sea(
    language,
):
    style_file = basemap(False, language).style_file

    ratios = [
        contrast(LIGHT.plain.color, ground)
        for ground in (land_colour(style_file), sea_colour(style_file))
    ]

    assert min(ratios) >= 3


def test_the_dark_look_is_the_one_that_the_owner_chose():
    assert DARK.fills == {"low": "#26241F", "medium": "#48443A", "high": "#716A5A"}
    assert DARK.alpha == 1
    assert (DARK.mark.color, DARK.mark.width) == ("#CDC5B2", 1)
    assert DARK.plain.width == 0


def test_a_colour_is_written_as_rgba_with_its_opacity():
    assert rgba("#0a141e", 0.5) == "rgba(10, 20, 30, 0.5)"


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("language", ["en", "fr"])
def test_the_below_id_is_a_layer_of_the_basemap_style_of_the_theme(dark, language):
    style = json.loads((STATIC_DIR / basemap(dark, language).style_file).read_text())

    assert look(dark).below in {layer["id"] for layer in style["layers"]}
