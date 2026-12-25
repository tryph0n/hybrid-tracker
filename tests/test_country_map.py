"""The cut script of the country map, and the cut file and table that it wrote."""

import hashlib
import importlib.util
import json

import pytest
from conftest import ROOT

from tracker.display.country_map import (
    OUTLINE_TABLE_PATH,
    outline_name,
    read_outline_folder,
    union,
)
from tracker.paths import STATIC_DIR
from tracker.schema import EUROPEAN_STATES

spec = importlib.util.spec_from_file_location(
    "cut_country_map", ROOT / "scripts" / "cut_country_map.py"
)
cut_map = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cut_map)

TABLE = json.loads(
    (ROOT / "src" / "tracker" / "reference" / "country_map.json").read_text()
)


def square(west, south, east, north):
    """A closed ring of a box."""
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


def feature(code, *rings_of_polygons):
    """A MultiPolygon feature; each argument is the list of rings of one polygon."""
    return {
        "type": "Feature",
        "properties": {"ISO_A2_EH": code},
        "geometry": {"type": "MultiPolygon", "coordinates": list(rings_of_polygons)},
    }


def collection(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def real_cut():
    return json.loads((STATIC_DIR / TABLE["file"]).read_text())


def codes_of(cut):
    return [f["properties"]["ISO_A2_EH"] for f in cut["features"]]


def points_of(cut_feature):
    return [
        point
        for polygon in cut_feature["geometry"]["coordinates"]
        for ring in polygon
        for point in ring
    ]


def test_the_cut_holds_one_non_empty_shape_for_each_european_state_and_no_other():
    cut = real_cut()
    codes = codes_of(cut)

    assert sorted(codes) == sorted(EUROPEAN_STATES)
    shapes = {f["properties"]["ISO_A2_EH"]: f for f in cut["features"]}
    for code in EUROPEAN_STATES:
        polygons = shapes[code]["geometry"]["coordinates"]
        assert polygons and all(len(polygon[0]) >= 4 for polygon in polygons), code


def test_cut_holds_no_point_outside_the_box_and_no_part_of_svalbard_or_jan_mayen():
    shapes = {f["properties"]["ISO_A2_EH"]: f for f in real_cut()["features"]}
    west, south, east, north = cut_map.CUT_BOX
    for shape in shapes.values():
        for x, y in points_of(shape):
            assert west <= x <= east and south <= y <= north

    norway = points_of(shapes["NO"])
    assert max(y for _, y in norway) < 74
    assert min(x for x, _ in norway) > -7


def test_the_name_of_the_cut_file_is_the_hash_of_its_content_and_the_table_gives_it():
    files = sorted(p.name for p in STATIC_DIR.glob("countries-*"))

    assert files == [TABLE["file"]]
    content = (STATIC_DIR / TABLE["file"]).read_bytes()
    assert (
        TABLE["file"] == f"countries-{hashlib.sha256(content).hexdigest()[:12]}.geojson"
    )
    assert content.endswith(b"\n")


def test_the_table_gives_the_map_ranges_of_the_script():
    assert TABLE["ranges"] == list(cut_map.MAP_RANGES)


def test_the_table_boxes_are_those_of_the_cut_file():
    assert cut_map.code_boxes(real_cut()) == TABLE["boxes"]


@pytest.mark.parametrize(
    ("ring", "expected"),
    [
        pytest.param(square(0, 0, 1, 1), [(0, 0), (1, 0), (1, 1), (0, 1)], id="inside"),
        pytest.param(square(20, 20, 21, 21), [], id="outside"),
        pytest.param(
            square(5, 5, 15, 8),
            [(10, 5), (5, 5), (5, 8), (10, 8)],
            id="crossing-one-edge",
        ),
    ],
)
def test_clip_ring_keeps_the_part_inside_the_box(ring, expected):
    clipped = cut_map.clip_ring([tuple(p) for p in ring], (0, 0, 10, 10))

    assert sorted(clipped) == sorted(expected)


def test_a_ring_that_rounds_to_less_than_three_points_is_dropped():
    tiny = [(1.0001, 1.0001), (1.0002, 1.0001), (1.0001, 1.0002)]

    assert cut_map.round_ring(tiny) == []
    assert cut_map.round_ring([(0.001, 0), (1.004, 0), (1.004, 1.0)]) == [
        [0.0, 0.0],
        [1.0, 0.0],
        [1.0, 1.0],
        [0.0, 0.0],
    ]


def test_cut_collection_drops_what_the_cut_leaves_empty_and_the_states_outside_the_list():
    outer = square(10, 40, 20, 50)
    far_hole = square(100, 40, 101, 41)
    source = collection(
        feature("AT", [outer, square(12, 42, 14, 44)]),
        feature("BE", [square(-170, -10, -160, -5)]),
        feature(
            "NO",
            [square(5, 60, 6, 61)],
            [square(19, 74.3, 19.3, 74.5)],
            [square(-9, 70.5, -8, 71)],
        ),
        feature("CH", [outer, far_hole]),
        feature("RU", [outer]),
    )

    cut = cut_map.cut_collection(source)

    assert codes_of(cut) == ["AT", "NO", "CH"]
    assert len(cut["features"][0]["geometry"]["coordinates"][0]) == 2
    assert len(cut["features"][1]["geometry"]["coordinates"]) == 1
    assert cut["features"][1]["geometry"]["coordinates"][0][0][0] == [5, 60]
    assert len(cut["features"][2]["geometry"]["coordinates"][0]) == 1


def test_code_boxes_use_only_the_parts_wholly_inside_the_map_ranges():
    mainland = [square(-9, 36, 3, 43)]
    canary = [square(-18, 27, -13, 29)]
    crossing = [square(40, 50, 50, 55)]
    pair = ([square(-20, 60, -14, 66)], [square(30, 35, 34, 36)])
    cut = collection(
        feature("ES", mainland, canary),
        feature("XX", crossing),
        feature("IS", *pair[:1]),
        feature("IS", *pair[1:]),
    )

    assert cut_map.code_boxes(cut) == {
        "ES": [-9, 36, 3, 43],
        "IS": [-20, 35, 34, 66],
    }


def test_write_cut_replaces_the_old_cut_file_and_writes_the_table_and_the_notice(
    tmp_path,
):
    static = tmp_path / "static"
    static.mkdir()
    (static / "countries-000000000000.geojson").write_text("old")
    table_path = tmp_path / "table.json"

    name = cut_map.write_cut(
        collection(feature("LU", [square(5.7, 49.4, 6.5, 50.2)])), static, table_path
    )

    assert sorted(p.name for p in static.iterdir()) == ["NOTICE.txt", name]
    digest = hashlib.sha256((static / name).read_bytes()).hexdigest()
    assert name == f"countries-{digest[:12]}.geojson"
    assert json.loads(table_path.read_text()) == {
        "file": name,
        "ranges": [-25.0, 34.0, 45.0, 72.0],
        "boxes": {"LU": [5.7, 49.4, 6.5, 50.2]},
    }
    notice = (static / "NOTICE.txt").read_text()
    assert "v5.1.2" in notice and "Public domain" in notice
    assert "the 43 states of the European list only" in notice


FONT_ENTRIES = (
    "fonts/A.woff2: a font, unchanged.\nVersion: 2.001\n"
    "\n"
    "fonts/B.woff2: a mono font, unchanged.\nVersion: 2.001\n"
)
OLD_MAP_ENTRY = "countries-000000000000.geojson: old cut,\nthe old line.\nVersion: 1\n"


def write_lu(static, table_path):
    return cut_map.write_cut(
        collection(feature("LU", [square(5.7, 49.4, 6.5, 50.2)])), static, table_path
    )


def test_write_cut_replaces_only_the_map_entry_of_the_notice(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "NOTICE.txt").write_text(OLD_MAP_ENTRY + "\n" + FONT_ENTRIES)

    name = write_lu(static, tmp_path / "table.json")

    notice = (static / "NOTICE.txt").read_text()
    assert notice.endswith("\n\n" + FONT_ENTRIES)
    head = notice.removesuffix("\n" + FONT_ENTRIES)
    assert head.startswith(f"{name}: a cut of Natural Earth")
    assert head.count(cut_map.FILE_PREFIX) == 1
    assert "countries-000000000000" not in notice


def test_write_cut_adds_the_map_entry_at_the_top_of_the_notice(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    new = write_lu(static, tmp_path / "table.json")
    created = (static / "NOTICE.txt").read_text()
    assert created.startswith(f"{new}: ") and created.count("\n\n") == 0

    (static / "NOTICE.txt").write_text(FONT_ENTRIES)
    name = write_lu(static, tmp_path / "table.json")
    notice = (static / "NOTICE.txt").read_text()
    assert notice.startswith(f"{name}: ")
    assert notice.endswith("\n\n" + FONT_ENTRIES)
    assert notice.count(cut_map.FILE_PREFIX) == 1


def test_write_cut_with_two_map_entries_changes_no_file(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    second = OLD_MAP_ENTRY.replace("000000000000", "111111111111")
    (static / "NOTICE.txt").write_text(OLD_MAP_ENTRY + "\n" + second)
    (static / "countries-000000000000.geojson").write_text("old")
    table_path = tmp_path / "table.json"
    table_path.write_text("table")
    before = {p.name: p.read_bytes() for p in static.iterdir()}

    with pytest.raises(ValueError, match="NOTICE.txt"):
        write_lu(static, table_path)

    assert {p.name: p.read_bytes() for p in static.iterdir()} == before
    assert table_path.read_text() == "table"


@pytest.mark.parametrize(
    ("boxes", "expected"),
    [
        pytest.param(
            [(-9, 36, 3, 43), (0, 40, 8, 50)], (-9, 36, 8, 50), id="two-overlapping"
        ),
        pytest.param([(-9, 36, 3, 43)], (-9, 36, 3, 43), id="one-alone"),
    ],
)
def test_union_gives_the_box_that_holds_all_the_boxes(boxes, expected):
    assert union(boxes) == expected


outline_spec = importlib.util.spec_from_file_location(
    "make_country_outline", ROOT / "scripts" / "make_country_outline.py"
)
make_outline = importlib.util.module_from_spec(outline_spec)
outline_spec.loader.exec_module(make_outline)


def test_the_outline_folder_is_the_hash_of_the_file_and_the_table_gives_it():
    table = json.loads(OUTLINE_TABLE_PATH.read_text())

    assert sorted(p.name for p in STATIC_DIR.glob("topojson-*")) == [table["folder"]]
    content = (STATIC_DIR / table["folder"] / outline_name()).read_bytes()
    assert table["folder"] == f"topojson-{hashlib.sha256(content).hexdigest()[:12]}"


def test_write_outline_twice_writes_the_same_file_and_replaces_old_folders(tmp_path):
    static = tmp_path / "static"
    (static / "topojson-000000000000").mkdir(parents=True)
    table_path = tmp_path / "table.json"

    first = make_outline.write_outline(static, table_path)
    content = (static / first / outline_name()).read_bytes()
    second = make_outline.write_outline(static, table_path)

    assert second == first
    assert first == read_outline_folder()
    assert sorted(p.name for p in static.iterdir()) == ["NOTICE.txt", first]
    assert (static / first / outline_name()).read_bytes() == content
    assert json.loads(table_path.read_text()) == {"folder": first}
    assert (static / "NOTICE.txt").read_text().count(f"{first}/") == 1
