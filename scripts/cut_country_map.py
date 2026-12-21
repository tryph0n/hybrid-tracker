"""Cut the Natural Earth admin-0 countries file for the countries map.

The map draws the shapes of this cut, which the browser fetches from
`/app/static/`. The script downloads the file at the pinned tag, keeps the
parts of each shape that lie inside the box of the cut (a shape that crosses the
box is clipped to it), rounds the coordinates, and writes:

- `src/static/countries-<hash>.geojson`: the cut, as compact JSON, where
  `<hash>` is the first 12 hex digits of the SHA-256 of its content, so a new
  cut never comes from an old copy in a browser. The script removes the other
  cut files of the folder.
- `src/static/NOTICE.txt`: the source URL, the version and the licence of the
  cut. The script writes only its own entry of this file and keeps the other
  entries (the fonts) as they are.
- `src/tracker/reference/country_map.json`: the name of the cut file, the
  lon/lat ranges of the map and, for each code of the cut, the box (west,
  south, east, north) of its parts that lie wholly inside those ranges.

Only the 43 states of the European list are kept (the data covers only them):
a neighbour shape would carry no data.

The shapes are found by the field `ISO_A2_EH`: `ISO_A2` holds `-99` for
France, Norway and Kosovo. The parts of Norway that ISO 3166-1 codes as `SJ`
(Svalbard, Jan Mayen) are left out, because the data counts by ISO code.

Usage (from the repository root):
    uv run python scripts/cut_country_map.py
"""

import hashlib
import json
import logging
import urllib.request
from pathlib import Path
from typing import Any

from tracker.schema import EUROPEAN_STATES

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "src" / "static"
TABLE_PATH = ROOT / "src" / "tracker" / "reference" / "country_map.json"

VERSION = "5.1.2"
SOURCE_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    f"v{VERSION}/geojson/ne_50m_admin_0_countries.geojson"
)
LICENCE = (
    "Public domain. Natural Earth terms of use: "
    "https://www.naturalearthdata.com/about/terms-of-use/"
)

CODE_FIELD = "ISO_A2_EH"
DECIMALS = 2
HASH_LENGTH = 12
FILE_PREFIX = "countries-"

Point = tuple[float, float]
Box = tuple[float, float, float, float]

# West, south, east, north. It holds every view that the fit of the map gives.
CUT_BOX: Box = (-64.0, 19.0, 86.0, 77.0)
# The lon/lat ranges of the map: only the parts inside them give the boxes.
MAP_RANGES: Box = (-25.0, 34.0, 45.0, 72.0)
# The parts of Norway coded `SJ`: Svalbard and Jan Mayen.
SJ_AREAS: dict[str, list[Box]] = {
    "NO": [(-180.0, 74.0, 180.0, 90.0), (-10.0, 70.0, -7.0, 72.0)]
}


def ring_box(ring: list[Point]) -> Box:
    """The west, south, east and north edges of a ring."""
    xs = [x for x, _ in ring]
    ys = [y for _, y in ring]
    return min(xs), min(ys), max(xs), max(ys)


def inside(box: Box, outer: Box) -> bool:
    """Whether `box` lies wholly inside `outer`."""
    return (
        box[0] >= outer[0]
        and box[1] >= outer[1]
        and box[2] <= outer[2]
        and box[3] <= outer[3]
    )


def clip_ring(ring: list[Point], box: Box) -> list[Point]:
    """Clip a ring to a box (Sutherland-Hodgman).

    Args:
        ring: The points of the ring, closed or open.
        box: West, south, east and north edges.

    Returns:
        The open ring of the clipped points, empty when nothing is left.
    """
    points = ring[:-1] if ring[0] == ring[-1] else list(ring)
    edges = [
        (0, box[0], True),
        (0, box[2], False),
        (1, box[1], True),
        (1, box[3], False),
    ]
    for axis, limit, keep_above in edges:
        clipped: list[Point] = []
        previous = points[-1] if points else (0.0, 0.0)
        for current in points:
            current_in = (
                current[axis] >= limit if keep_above else current[axis] <= limit
            )
            previous_in = (
                previous[axis] >= limit if keep_above else previous[axis] <= limit
            )
            if current_in != previous_in:
                t = (limit - previous[axis]) / (current[axis] - previous[axis])
                x = previous[0] + t * (current[0] - previous[0])
                y = previous[1] + t * (current[1] - previous[1])
                clipped.append((limit, y) if axis == 0 else (x, limit))
            if current_in:
                clipped.append(current)
            previous = current
        points = clipped
    return points


def round_ring(points: list[Point]) -> list[list[float]]:
    """Round the points, drop repeated ones and close the ring.

    Returns an empty list when fewer than three different points are left.
    """
    rounded: list[Point] = []
    for x, y in points:
        point = (round(x, DECIMALS), round(y, DECIMALS))
        if not rounded or rounded[-1] != point:
            rounded.append(point)
    if len(rounded) > 1 and rounded[0] == rounded[-1]:
        rounded.pop()
    if len(rounded) < 3:
        return []
    return [[x, y] for x, y in [*rounded, rounded[0]]]


def cut_ring(ring: list[Any]) -> list[list[float]]:
    """A ring of the source, clipped to the cut box and rounded."""
    return round_ring(clip_ring([(p[0], p[1]) for p in ring], CUT_BOX))


def cut_polygon(rings: list[Any], code: str) -> list[list[list[float]]]:
    """The clipped polygon, or an empty list when the cut leaves no outer ring."""
    sj_areas = SJ_AREAS.get(code, [])
    outer_box = ring_box([(p[0], p[1]) for p in rings[0]])
    if any(inside(outer_box, area) for area in sj_areas):
        return []
    outer = cut_ring(rings[0])
    if not outer:
        return []
    holes = [cut_ring(hole) for hole in rings[1:]]
    return [outer, *[hole for hole in holes if hole]]


def cut_collection(collection: dict[str, Any]) -> dict[str, Any]:
    """The features of the 43 states of the European list, clipped to the box of the cut."""
    features = []
    for feature in collection["features"]:
        code = feature["properties"][CODE_FIELD]
        if code not in EUROPEAN_STATES:
            continue
        geometry = feature["geometry"]
        polygons = (
            [geometry["coordinates"]]
            if geometry["type"] == "Polygon"
            else geometry["coordinates"]
        )
        parts = [cut_polygon(polygon, code) for polygon in polygons]
        parts = [part for part in parts if part]
        if parts:
            features.append(
                {
                    "type": "Feature",
                    "properties": {CODE_FIELD: code},
                    "geometry": {"type": "MultiPolygon", "coordinates": parts},
                }
            )
    return {"type": "FeatureCollection", "features": features}


def code_boxes(cut: dict[str, Any]) -> dict[str, list[float]]:
    """For each code, the box of its parts that lie wholly inside the map ranges.

    A code with no such part has no box.
    """
    boxes: dict[str, list[float]] = {}
    for feature in cut["features"]:
        code = feature["properties"][CODE_FIELD]
        for polygon in feature["geometry"]["coordinates"]:
            box = ring_box([(p[0], p[1]) for p in polygon[0]])
            if not inside(box, MAP_RANGES):
                continue
            old = boxes.get(code)
            if old is None:
                boxes[code] = list(box)
            else:
                boxes[code] = [
                    min(old[0], box[0]),
                    min(old[1], box[1]),
                    max(old[2], box[2]),
                    max(old[3], box[3]),
                ]
    return dict(sorted(boxes.items()))


def serialize(value: object) -> bytes:
    """Compact JSON."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def hashed_name(content: bytes) -> str:
    """The name of the cut file: the first 12 hex digits of the SHA-256."""
    return f"{FILE_PREFIX}{hashlib.sha256(content).hexdigest()[:HASH_LENGTH]}.geojson"


def merge_notice(old: str | None, entry: str) -> str:
    """Put the entry of the map in the text of `NOTICE.txt`.

    The entries are separated by a blank line. The entry of the map is the one
    that starts with `FILE_PREFIX`: it is replaced in its place, and every other
    entry stays as it is. With no such entry, the new one goes at the top.

    Args:
        old: The text of `NOTICE.txt`, or None when the file does not exist.
        entry: The new entry of the map, with its final newline.

    Returns:
        The new text of `NOTICE.txt`.

    Raises:
        ValueError: When the text holds more than one entry of the map.
    """
    if not old:
        return entry
    blocks = old.split("\n\n")
    own = [i for i, block in enumerate(blocks) if block.startswith(FILE_PREFIX)]
    if len(own) > 1:
        raise ValueError(
            f"NOTICE.txt holds {len(own)} entries that start with {FILE_PREFIX!r}; "
            "keep one and run the script again"
        )
    if not own:
        return f"{entry}\n{old}"
    block = blocks[own[0]]
    blocks[own[0]] = entry.rstrip("\n") + block[len(block.rstrip("\n")) :]
    return "\n\n".join(blocks)


def write_cut(collection: dict[str, Any], static_dir: Path, table_path: Path) -> str:
    """Write the cut file, the notice and the table.

    Returns:
        The name of the cut file.
    """
    cut = cut_collection(collection)
    # The end-of-file hook of pre-commit adds a final newline; the hash must cover it.
    content = serialize(cut) + b"\n"
    name = hashed_name(content)
    notice_path = static_dir / "NOTICE.txt"
    old_notice = notice_path.read_text() if notice_path.exists() else None
    notice = merge_notice(
        old_notice,
        f"{name}: a cut of Natural Earth 1:50m admin-0 countries,\n"
        "the 43 states of the European list only.\n"
        f"Source: {SOURCE_URL}\n"
        f"Version: {VERSION}\n"
        f"Licence: {LICENCE}\n"
        "Made again with: uv run python scripts/cut_country_map.py\n",
    )
    static_dir.mkdir(parents=True, exist_ok=True)
    for old in static_dir.glob(f"{FILE_PREFIX}*.geojson"):
        old.unlink()
    (static_dir / name).write_bytes(content)
    notice_path.write_text(notice)
    table = {
        "file": name,
        "ranges": list(MAP_RANGES),
        "boxes": code_boxes(cut),
    }
    table_path.write_bytes(serialize(table) + b"\n")
    return name


def main() -> None:
    """Download the source file and write the cut."""
    logging.basicConfig(level=logging.INFO)
    with urllib.request.urlopen(SOURCE_URL, timeout=60) as response:
        collection = json.load(response)
    logger.info("wrote %s", write_cut(collection, STATIC_DIR, TABLE_PATH))


if __name__ == "__main__":
    main()
