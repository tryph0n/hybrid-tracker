"""The script that makes the basemap style files, and the files and table that it wrote."""

import hashlib
import json
import math
import re

import make_basemap_styles as make
import pytest
from colour_helpers import contrast, land_colour, sea_colour

from tracker.display.basemap_files import THEMES, read_files
from tracker.display.design import blend
from tracker.display.i18n import LANGUAGES
from tracker.paths import STATIC_DIR

FILES = read_files()

LOOK_FILLS = {"low": "#26241F", "medium": "#48443A", "high": "#716A5A"}
"""The dark fills of the table "Look values" of #867."""

NIGHT_LINES = [
    "coastline",
    "coastline_z6",
    "boundary_maritime",
    "boundary_edge",
    "boundary_country",
    "boundary_disputed",
]


def style_file(theme, language):
    return json.loads((STATIC_DIR / FILES[theme][language]).read_text())


def text_fields(style):
    return [
        layer["layout"]["text-field"]
        for layer in style["layers"]
        if "text-field" in layer.get("layout", {})
    ]


def small_style(*layers):
    return {
        "version": 8,
        "sources": {"openmaptiles": {}, "ne2_shaded": {}},
        "layers": list(layers),
    }


def label(layer_id, text_field, **layout):
    return {
        "id": layer_id,
        "source": "openmaptiles",
        "layout": {"text-field": text_field, **layout},
    }


NAME = ["get", "name"]
REF = ["to-string", ["get", "ref"]]


def dark_small_style(*layers):
    names = [label(place, NAME) for place in make.PLACE_LAYERS]
    names += [
        {"id": "boundary_country_z0-4", "source": "openmaptiles", "paint": {}},
        {"id": "boundary_country_z5-", "source": "openmaptiles", "paint": {}},
    ]
    style = small_style(*names, *layers)
    style["layers"] = [{"paint": {}, **layer} for layer in style["layers"]]
    return style


def layer_of(style, layer_id):
    (layer,) = [layer for layer in style["layers"] if layer["id"] == layer_id]
    return layer


def holds(expression, feature):
    """Evaluate the filter expressions that the dark lines use, on one tile feature."""
    operator, *args = expression
    if operator == "get":
        return feature.get(args[0])
    if operator == "has":
        return args[0] in feature
    values = [holds(arg, feature) if isinstance(arg, list) else arg for arg in args]
    if operator == "==":
        return values[0] == values[1]
    if operator == "!=":
        return values[0] != values[1]
    if operator == "!":
        return not values[0]
    if operator == "all":
        return all(values)
    if operator == "any":
        return any(values)
    raise AssertionError(operator)


def effective_edge(edge, ground):
    return blend(edge["paint"]["line-color"], ground, edge["paint"]["line-opacity"])


def night_grounds(style_file):
    land, sea = land_colour(style_file), sea_colour(style_file)
    return [land, sea, *LOOK_FILLS.values()]


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_the_table_names_an_existing_style_file_for_each_theme_and_language(
    theme, language
):
    assert (STATIC_DIR / FILES[theme][language]).is_file()


def test_the_folder_holds_no_style_file_that_the_table_does_not_name():
    named = {name for theme in FILES.values() for name in theme.values()}

    assert {p.name for p in STATIC_DIR.glob("basemap-*")} == named
    assert set(FILES) == set(THEMES)


def test_the_name_of_each_style_file_is_the_hash_of_its_content():
    for theme in FILES.values():
        for name in theme.values():
            content = (STATIC_DIR / name).read_bytes()
            assert name.endswith(f"-{hashlib.sha256(content).hexdigest()[:12]}.json")
            assert content.endswith(b"\n")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_each_name_label_reads_the_language_then_latin_then_local_and_road_numbers_read_ref(
    theme, language
):
    fields = text_fields(style_file(theme, language))
    expected = [
        "coalesce",
        ["get", f"name:{language}"],
        ["get", "name:latin"],
        ["get", "name"],
    ]

    assert fields.count(expected) >= 12
    assert fields.count(REF) >= 1
    assert all(field in (expected, REF) for field in fields)


@pytest.mark.parametrize("theme", THEMES)
def test_no_layer_asks_for_the_icon_circle_11_and_the_unused_source_is_gone(theme):
    style = style_file(theme, "en")

    assert "circle-11" not in json.dumps(
        [layer.get("layout") for layer in style["layers"]]
    )
    assert "ne2_shaded" not in style["sources"]


def test_localize_changes_name_labels_only_and_drops_the_bad_icon_and_the_unused_source():
    source = small_style(
        label("place", ["get", "name_en"], **{"icon-image": ["step", 1, "circle-11"]}),
        label("shield", REF, **{"icon-image": "road_2"}),
    )

    result = make.localize(source, "fr", "test")

    place, shield = result["layers"]
    assert place["layout"] == {
        "text-field": ["coalesce", ["get", "name:fr"], ["get", "name:latin"], NAME]
    }
    assert shield["layout"] == {"text-field": REF, "icon-image": "road_2"}
    assert "ne2_shaded" not in result["sources"]
    assert "ne2_shaded" in source["sources"]


@pytest.mark.parametrize(
    ("layers", "message"),
    [
        pytest.param([label("roads", REF)], "no name label", id="no-name-label"),
        pytest.param(
            [label("a", NAME), label("b", ["literal", "x"])],
            "neither a name nor ref",
            id="unknown-text-field",
        ),
        pytest.param(
            [label("a", NAME), {"id": "hill", "source": "ne2_shaded"}],
            "reads ne2_shaded",
            id="layer-reads-the-removed-source",
        ),
    ],
)
def test_localize_stops_on_a_style_it_cannot_change_safely(layers, message):
    with pytest.raises(ValueError, match=message):
        make.localize(small_style(*layers), "en", "test")


def snapshot(folder):
    return {
        p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def test_a_download_that_fails_changes_no_file(tmp_path, monkeypatch):
    (tmp_path / "NOTICE.txt").write_text("old\n")
    table = tmp_path / "table.json"
    table.write_text("old")
    before = snapshot(tmp_path)
    monkeypatch.setattr(make, "STATIC_DIR", tmp_path)
    monkeypatch.setattr(make, "TABLE_PATH", table)

    def fail(url):
        raise OSError("down")

    monkeypatch.setattr(make.http, "get_json", fail)

    with pytest.raises(OSError, match="down"):
        make.main()

    assert snapshot(tmp_path) == before


def test_a_style_with_no_name_label_changes_no_file(tmp_path):
    styles = {
        "light": small_style(label("a", NAME)),
        "dark": small_style(label("roads", REF)),
    }
    (tmp_path / "NOTICE.txt").write_text("old\n")
    before = snapshot(tmp_path)

    with pytest.raises(ValueError, match="no name label"):
        make.write_files(styles, {}, tmp_path, tmp_path / "table.json", "2026-01-01")

    assert snapshot(tmp_path) == before


def test_write_files_replaces_its_old_files_and_its_notice_entry_and_keeps_the_others(
    tmp_path,
):
    other = "fonts/A.woff2: a font, unchanged.\nVersion: 1\n"
    (tmp_path / "NOTICE.txt").write_text(other)
    (tmp_path / "basemap-light-en-000000000000.json").write_text("old")
    styles = {
        "light": small_style(label("a", NAME)),
        "dark": dark_small_style(),
    }
    licences = {"bright.txt": b"licence \n"}

    for copied in ("2026-01-01", "2026-02-02"):
        table = make.write_files(
            styles, licences, tmp_path, tmp_path / "table.json", copied
        )

    names = sorted(p.name for p in tmp_path.glob("basemap-*"))
    assert names == sorted(n for theme in table.values() for n in theme.values())
    assert (tmp_path / "licences" / "bright.txt").read_bytes() == b"licence \n"
    notice = (tmp_path / "NOTICE.txt").read_text()
    assert notice.endswith("\n\n" + other)
    assert "Copied: 2026-02-02" in notice and "2026-01-01" not in notice
    assert notice.count("basemap-") == len(names)
    assert json.loads((tmp_path / "table.json").read_text()) == {"files": table}


def test_the_notice_names_the_style_files_says_what_changed_and_keeps_the_other_entries_and_the_licence_copies_exist():
    notice = (STATIC_DIR / "NOTICE.txt").read_text()

    for theme in FILES.values():
        for name in theme.values():
            assert name in notice
    for text in (
        "openfreemap.org/styles",
        "Copied: ",
        "Change: ",
        "BSD 3-Clause",
        "CC BY 4.0",
        "MIT",
        "In the dark files only",
    ):
        assert text in notice
    assert "countries-" in notice and "fonts/AtkinsonHyperlegibleNext" in notice
    for licence in ("bright.txt", "dark.txt", "openfreemap-changes.txt"):
        assert "Copyright" in (STATIC_DIR / "licences" / licence).read_text()


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_country_border_or_its_dark_edge_reaches_3_to_1_on_the_land_the_sea_and_each_fill(
    language,
):
    style = style_file("dark", language)
    border = layer_of(style, "boundary_country")["paint"]["line-color"]
    edge = layer_of(style, "boundary_edge")

    for ground in night_grounds(FILES["dark"][language]):
        best = max(
            contrast(border, ground), contrast(effective_edge(edge, ground), ground)
        )
        assert best >= 3, ground


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_coastline_reaches_3_to_1_on_the_low_fill_the_land_and_the_sea(language):
    style = style_file("dark", language)
    coast = layer_of(style, "coastline")["paint"]["line-color"]
    file = FILES["dark"][language]

    for ground in (LOOK_FILLS["low"], land_colour(file), sea_colour(file)):
        assert contrast(coast, ground) >= 3, ground


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_lines_are_in_the_order_of_the_table_under_the_place_names_and_over_the_region_borders(
    language,
):
    ids = [layer["id"] for layer in style_file("dark", language)["layers"]]
    first = ids.index("coastline")

    assert ids[first : first + len(NIGHT_LINES)] == NIGHT_LINES
    assert ids.index("boundary_state") < first
    assert all(
        ids.index(i) > first + len(NIGHT_LINES) - 1
        for i in ids
        if i.startswith("place_")
    )


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    ("feature", "solid", "dashed"),
    [
        pytest.param({"admin_level": 2}, True, False, id="plain-border"),
        pytest.param(
            {"admin_level": 2, "disputed": 1, "claimed_by": "RU"},
            False,
            True,
            id="crimea",
        ),
        pytest.param({"admin_level": 2, "maritime": 1}, False, False, id="at-sea"),
        pytest.param(
            {"admin_level": 2, "claimed_by": "RU"}, False, False, id="claimed-only"
        ),
    ],
)
def test_a_disputed_or_claimed_border_is_never_solid_and_a_disputed_one_is_dashed(
    language, feature, solid, dashed
):
    style = style_file("dark", language)
    country = layer_of(style, "boundary_country")
    disputed = layer_of(style, "boundary_disputed")

    assert holds(country["filter"], feature) is solid
    assert holds(disputed["filter"], feature) is dashed
    assert "minzoom" not in country and "maxzoom" not in country
    assert "line-dasharray" in disputed["paint"]
    assert "line-dasharray" not in country["paint"]


def test_the_solid_and_the_disputed_filters_are_those_of_the_light_style():
    light = style_file("light", "en")
    dark = style_file("dark", "en")

    assert (
        layer_of(dark, "boundary_country")["filter"]
        == layer_of(light, "boundary_2")["filter"]
    )
    assert (
        layer_of(dark, "boundary_disputed")["filter"]
        == layer_of(light, "boundary_disputed")["filter"]
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_dark_edge_lies_under_each_solid_or_disputed_border_and_not_under_a_sea_border(
    language,
):
    edge = layer_of(style_file("dark", language), "boundary_edge")["filter"]

    assert holds(edge, {"admin_level": 2}) is True
    assert holds(edge, {"admin_level": 2, "disputed": 1, "claimed_by": "RU"}) is True
    assert holds(edge, {"admin_level": 4, "disputed": 1, "claimed_by": "RU"}) is True
    assert holds(edge, {"admin_level": 2, "maritime": 1}) is False


def rgb_of(colour):
    """The `#rrggbb` of a CSS `rgba(r, g, b, a)` colour, without its opacity."""
    red, green, blue = map(int, re.findall(r"\d+", colour)[:3])
    return f"#{red:02x}{green:02x}{blue:02x}"


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_place_name_reaches_4_5_to_1_on_its_halo(language):
    layers = [
        layer
        for layer in style_file("dark", language)["layers"]
        if layer["id"].startswith("place_")
    ]

    assert layers
    for layer in layers:
        paint = layer["paint"]
        halo = rgb_of(paint["text-halo-color"])
        assert contrast(paint["text-color"], halo) >= 4.5, layer["id"]


def opacity_at(layer, zoom):
    opacity = layer["paint"].get("line-opacity", 1)
    if not isinstance(opacity, list):
        return opacity
    _, _, value, *steps = opacity
    for start, step_value in zip(steps[::2], steps[1::2], strict=True):
        if zoom >= start:
            value = step_value
    return value


def coast_tile_zooms(style, zoom):
    """The zoom of the tiles that each visible coast layer reads at a map zoom."""
    return [
        min(math.floor(zoom), style["sources"][layer["source"]].get("maxzoom", 22))
        for layer in style["layers"]
        if layer.get("source-layer") == "water"
        and layer["type"] == "line"
        and layer.get("minzoom", 0) <= zoom < layer.get("maxzoom", 25)
        and opacity_at(layer, zoom) > 0
    ]


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("zoom", [0, 3.5, 5.99, 6, 6.5, 6.99, 7, 9, 12])
def test_the_coast_is_drawn_at_each_zoom_and_never_from_the_tiles_of_zoom_6(
    language, zoom
):
    style = style_file("dark", language)

    tile_zooms = coast_tile_zooms(style, zoom)

    assert len(tile_zooms) == 1
    assert tile_zooms != [6]


def without_layer(layer_id):
    def change(style):
        style["layers"] = [
            layer for layer in style["layers"] if layer["id"] != layer_id
        ]

    return change


def without_source(style):
    del style["sources"]["openmaptiles"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param(
            without_layer("boundary_country_z5-"),
            "no layer boundary_country_z5-",
            id="country-border-layer",
        ),
        pytest.param(
            without_layer("place_state"), "no layer place_state", id="place-name-layer"
        ),
        pytest.param(without_source, "no source openmaptiles", id="tiles-source"),
    ],
)
def test_the_script_stops_and_changes_no_file_when_a_layer_or_source_that_it_changes_is_missing(
    tmp_path, change, message
):
    dark = dark_small_style()
    change(dark)
    styles = {"light": small_style(label("a", NAME)), "dark": dark}
    (tmp_path / "NOTICE.txt").write_text("old\n")
    before = snapshot(tmp_path)

    with pytest.raises(ValueError, match=message):
        make.write_files(styles, {}, tmp_path, tmp_path / "table.json", "2026-01-01")

    assert snapshot(tmp_path) == before


def test_night_lines_refuses_a_style_that_has_a_coastline_already():
    dark = dark_small_style({"id": "coastline", "source": "openmaptiles"})

    with pytest.raises(ValueError, match="exists already"):
        make.night_lines(dark, "test")
