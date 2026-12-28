"""What the map style draws for each GNSS cell, read as MapLibre reads it."""

import json

import pandas as pd
import pytest

from tracker.display import gnss_look, gnss_style
from tracker.display.basemap import basemap, read_style
from tracker.paths import STATIC_DIR

LOW, MEDIUM, HIGH = (0, 1000), (50, 1000), (500, 1000)
FEW = (5, 10)
"""High, with the mark: 10 aircraft-hours in all."""


def styled(small, larger, dark=False, language="en"):
    """The style of the theme with these cells: the two counts of each id, or None."""
    return gnss_style.with_cells(
        read_style(basemap(dark, language).style_file),
        cells(larger, "/larger.geojson"),
        cells(small, "/small.geojson"),
        dark,
    )


def cells(counts, url):
    rows = [(cell, *pair) for cell, pair in enumerate(counts) if pair is not None]
    columns = ["cell_id", "low_quality_count", "total_aircraft_count"]
    return gnss_style.Cells(pd.DataFrame(rows, columns=columns), url, len(counts))


def value(expression, cell):
    """The value of a `match` on the id of a cell, or of a plain value."""
    if not isinstance(expression, list):
        return expression
    kind, read, *cases, other = expression
    assert (kind, read) == ("match", ["id"])
    assert cases, "MapLibre refuses a match with no case"
    assert all(cases[::2]), "MapLibre refuses an empty list of ids"
    pairs = zip(cases[::2], cases[1::2], strict=True)
    return next((out for ids, out in pairs if cell in ids), other)


def at_zoom(expression, zoom):
    """The value of a plain number or of a `step` on the zoom, as MapLibre reads it."""
    if not isinstance(expression, list):
        return expression
    kind, read, below, *stops = expression
    assert (kind, read) == ("step", ["zoom"])
    stops = list(zip(stops[::2], stops[1::2], strict=True))
    return next((out for stop, out in reversed(stops) if zoom >= stop), below)


def drawn(style, source, cell):
    """The fills of a cell, and its outlines as (colour, width)."""
    layers = [
        (layer["type"], layer["paint"])
        for layer in style["layers"]
        if layer.get("source") == source and value(layer["filter"], cell)
    ]
    return (
        [value(paint["fill-color"], cell) for kind, paint in layers if kind == "fill"],
        [
            (paint["line-color"], paint["line-width"])
            for kind, paint in layers
            if kind == "line"
        ],
    )


@pytest.mark.parametrize("dark", [False, True])
def test_each_cell_has_the_look_of_the_theme_and_a_cell_with_no_data_is_not_drawn(dark):
    counts = [LOW, MEDIUM, None, HIGH, FEW]
    look = gnss_look.look(dark)
    fill = {level: gnss_look.fill_rgba(level, dark) for level in gnss_look.LEVELS}
    plain = [(look.plain.color, look.plain.width)] if look.plain.width else []
    expected = [
        ([fill["low"]], plain),
        ([fill["medium"]], plain),
        ([], []),
        ([fill["high"]], plain),
        ([fill["high"]], [(look.mark.color, look.mark.width)]),
    ]

    style = styled(small=counts, larger=counts[::-1], dark=dark)

    assert [drawn(style, "gnss-small", cell) for cell in range(5)] == expected
    assert [drawn(style, "gnss-larger", cell) for cell in range(5)] == expected[::-1]


@pytest.mark.parametrize("dark", [False, True])
def test_the_small_cells_fills_and_outlines_are_clear_under_the_switch_zoom_and_opaque_from_it(
    dark,
):
    style = styled(small=[LOW, FEW], larger=[LOW, FEW], dark=dark)
    layers = [layer for layer in style["layers"] if layer.get("source") == "gnss-small"]

    opacities = [
        (layer["type"], at_zoom(layer["paint"][f"{layer['type']}-opacity"], zoom))
        for layer in layers
        for zoom in (
            gnss_style.PREPARE_ZOOM,
            gnss_style.SWITCH_ZOOM - 0.01,
            gnss_style.SWITCH_ZOOM,
            6,
        )
    ]

    assert {kind for kind, _ in opacities} == {"fill", "line"}
    assert [opacity for _, opacity in opacities] == [0, 0, 1, 1] * len(layers)


@pytest.mark.parametrize(
    ("counts", "levels"),
    [
        ([LOW, LOW], ["low", "low"]),
        ([HIGH, LOW], ["high", "low"]),
    ],
    ids=["low-only-and-no-mark", "no-medium"],
)
def test_a_period_that_misses_a_level_or_the_mark_gives_a_valid_style(counts, levels):
    style = styled(small=counts, larger=counts)

    fills = [drawn(style, "gnss-small", cell)[0] for cell in range(len(counts))]

    assert fills == [[gnss_look.fill_rgba(level, False)] for level in levels]


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("language", ["en", "fr"])
def test_the_cells_go_just_before_the_layer_of_the_look_and_the_basemap_does_not_change(
    dark, language
):
    file = basemap(dark, language).style_file
    before = json.loads((STATIC_DIR / file).read_text())

    layers = styled(small=[LOW, FEW], larger=[LOW, FEW], dark=dark, language=language)[
        "layers"
    ]

    place = [layer["id"] for layer in layers].index(gnss_look.look(dark).below)
    added = len(layers) - len(before["layers"])
    assert {layer["source"] for layer in layers[place - added : place]} == {
        "gnss-larger",
        "gnss-small",
    }
    assert layers[: place - added] + layers[place:] == before["layers"]
    assert read_style(file) == before


def test_the_dark_cells_go_under_both_coast_layers():
    ids = [layer["id"] for layer in styled([LOW], [LOW], dark=True)["layers"]]
    last_cell = max(i for i, layer in enumerate(ids) if layer.startswith("gnss"))

    assert last_cell < ids.index("coastline") < ids.index("coastline_z6")


def test_the_style_does_not_grow_with_the_cells_of_the_lowest_level():
    few, many = [LOW] * 2, [LOW] * 5000

    sizes = [len(json.dumps(styled(small=n, larger=n))) for n in (few, many)]

    assert sizes[0] == sizes[1]
