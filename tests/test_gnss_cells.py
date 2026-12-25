"""The script that makes the shapes of the GNSS layer cells, and the file that it wrote."""

import importlib.util
import json

import h3
import pytest
from conftest import ROOT

from tracker.paths import STATIC_DIR
from tracker.sources import stanford

spec = importlib.util.spec_from_file_location(
    "make_gnss_cells", ROOT / "scripts" / "make_gnss_cells.py"
)
make_cells = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_cells)

TABLE_PATH = ROOT / "src" / "tracker" / "reference" / "gnss_cells.json"
TABLE = json.loads(TABLE_PATH.read_text())
PARIS_CELL = "841fb47ffffffff"
PARIS_RING = [
    [2.2491, 49.0362],
    [1.9384, 48.9796],
    [1.8747, 48.7581],
    [2.1202, 48.594],
    [2.4286, 48.6508],
    [2.4939, 48.8716],
    [2.2491, 49.0362],
]


def test_the_file_that_the_table_names_is_in_the_static_folder_with_its_notice_entry():
    assert (STATIC_DIR / TABLE["file"]).is_file()
    assert TABLE["file"] in (STATIC_DIR / "NOTICE.txt").read_text()


def test_a_known_cell_has_its_known_shape_and_each_feature_has_the_id_of_its_place():
    shapes = json.loads((STATIC_DIR / TABLE["file"]).read_text())["features"]
    cells = TABLE["cells"]
    assert len(shapes) == len(cells)
    assert [shape["id"] for shape in shapes] == list(range(len(cells)))
    paris = shapes[cells.index(PARIS_CELL)]
    assert paris["geometry"]["coordinates"] == [PARIS_RING]


@pytest.mark.parametrize(
    ("lat_edge", "lon_edge", "expected"),
    [
        pytest.param(0.0, 0.0, [PARIS_CELL], id="centre-on-the-north-and-east-bounds"),
        pytest.param(-1e-6, 0.0, [], id="centre-just-north-of-the-box"),
        pytest.param(0.0, -1e-6, [], id="centre-just-east-of-the-box"),
    ],
)
def test_a_cell_whose_centre_is_on_a_bound_of_the_box_is_kept_and_one_just_outside_is_not(
    monkeypatch, lat_edge, lon_edge, expected
):
    lat, lon = h3.cell_to_latlng(PARIS_CELL)
    monkeypatch.setattr(stanford, "LAT_RANGE", (lat - 0.01, lat + lat_edge))
    monkeypatch.setattr(stanford, "LON_RANGE", (lon - 0.01, lon + lon_edge))
    assert make_cells.cells_in_box() == expected


def test_running_the_script_again_writes_the_same_file_with_the_same_name(tmp_path):
    cells = make_cells.cells_in_box()
    table_path = tmp_path / "gnss_cells.json"
    first = make_cells.write_cells(cells, tmp_path, table_path)
    content = (tmp_path / first).read_bytes()
    table = table_path.read_bytes()
    second = make_cells.write_cells(cells, tmp_path, table_path)
    assert second == first
    assert (tmp_path / second).read_bytes() == content
    assert table_path.read_bytes() == table
    assert first == TABLE["file"]
    assert cells == TABLE["cells"]
