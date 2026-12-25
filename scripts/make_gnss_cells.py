"""Make the shapes of the H3 cells of the GNSS interference layer.

The layer of the Geography page colours H3 cells of resolution 4. The browser
fetches their shapes from `/app/static/`, so the figure holds the values and not
the shapes, and the app needs no `h3`. The script writes:

- `src/static/gnss-cells-<hash>.geojson`: one feature for each cell of resolution
  4 whose centre is in the box of the data (`stanford.centre_in_box`, bounds
  included), with an integer `id` from 0 in the order of the cell index, and the
  coordinates at 4 decimals. `<hash>` is the first 12 hex digits of the SHA-256 of
  the content. The script removes the other files of this name.
- `src/static/NOTICE.txt`: its entry. The script writes only its own entry.
- `src/tracker/reference/gnss_cells.json`: the name of the file and `cells`, the
  H3 index of each feature in the order of its id. This list is the one home of
  the order: the app reads the ids from it and the guard of the data run looks
  the cells up in it.

The output depends on the `h3` version only, so a new run gives the same file.

Usage (from the repository root):
    uv run python scripts/make_gnss_cells.py
"""

import logging
from pathlib import Path
from typing import Any

import h3

from tracker.display.static_files import hashed_name, merge_notice, serialize
from tracker.paths import STATIC_DIR
from tracker.sources.stanford import centre_in_box

logger = logging.getLogger(__name__)

RESOLUTION = 4
DECIMALS = 4
FILE_PREFIX = "gnss-cells-"
TABLE_PATH = (
    Path(__file__).parents[1] / "src" / "tracker" / "reference" / "gnss_cells.json"
)
LICENCE = (
    "Apache 2.0, the licence of the code. The file is computed with h3 "
    f"{h3.__version__} (Apache 2.0, https://h3geo.org/) from the grid alone."
)


def cells_in_box() -> list[str]:
    """The H3 cells of the resolution whose centre is in the box, by cell index."""
    cells = [
        child
        for base in h3.get_res0_cells()
        for child in h3.cell_to_children(base, RESOLUTION)
        if centre_in_box(*h3.cell_to_latlng(child))
    ]
    return sorted(cells, key=h3.str_to_int)


def feature(cell_id: int, cell: str) -> dict[str, Any]:
    """The polygon of one cell, as a closed ring of [lon, lat]."""
    ring = [
        [round(lng, DECIMALS), round(lat, DECIMALS)]
        for lat, lng in h3.cell_to_boundary(cell)
    ]
    ring.append(ring[0])
    return {
        "type": "Feature",
        "id": cell_id,
        "properties": {},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


def write_cells(cells: list[str], static_dir: Path, table_path: Path) -> str:
    """Write the shapes file, the notice and the table.

    Args:
        cells: The H3 cells, in the order of their ids.
        static_dir: The folder of the static files.
        table_path: The reference JSON.

    Returns:
        The name of the shapes file.
    """
    collection = {
        "type": "FeatureCollection",
        "features": [feature(i, cell) for i, cell in enumerate(cells)],
    }
    # The end-of-file hook of pre-commit adds a final newline; the hash must cover it.
    content = serialize(collection) + b"\n"
    name = hashed_name(content, FILE_PREFIX, ".geojson")
    notice_path = static_dir / "NOTICE.txt"
    old_notice = notice_path.read_text() if notice_path.exists() else None
    notice = merge_notice(
        old_notice,
        f"{name}: the shapes of the {len(cells)} H3 cells of resolution {RESOLUTION}\n"
        "whose centre is in the box of the data. It holds the H3 grid of the box\n"
        "and no data of the source.\n"
        f"Source: made for this project with h3 {h3.__version__}.\n"
        f"Licence: {LICENCE}\n"
        "Made again with: uv run python scripts/make_gnss_cells.py\n",
        FILE_PREFIX,
    )
    static_dir.mkdir(parents=True, exist_ok=True)
    for old in static_dir.glob(f"{FILE_PREFIX}*.geojson"):
        old.unlink()
    (static_dir / name).write_bytes(content)
    notice_path.write_text(notice)
    table_path.write_bytes(serialize({"file": name, "cells": cells}) + b"\n")
    return name


def main() -> None:
    """Make the shapes of the cells of the box."""
    logging.basicConfig(level=logging.INFO)
    logger.info("wrote %s", write_cells(cells_in_box(), STATIC_DIR, TABLE_PATH))


if __name__ == "__main__":
    main()
