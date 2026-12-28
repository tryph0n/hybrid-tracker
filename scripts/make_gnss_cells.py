"""Make the shapes of the H3 cells of the GNSS interference layer.

The layer of the Geography page colours H3 cells of resolution 4 (about 45 km)
and, zoomed out, the cells of resolution 3 (about 120 km) that hold them. The
browser fetches their shapes from `/app/static/`, so the figure holds the values
and not the shapes, and the app needs no `h3`. The script writes:

- `src/static/gnss-cells-<hash>.geojson`: one feature for each cell of resolution
  4 whose centre is in the box of the data (`stanford.centre_in_box`, bounds
  included), with an integer `id` from 0 in the order of the cell index, and the
  coordinates at 4 decimals. `<hash>` is the first 12 hex digits of the SHA-256 of
  the content. The script removes the other files of this name.
- `src/static/gnss-cells-r3-<hash>.geojson`: one feature for each cell of
  resolution 3 that is the parent of a cell of the first file, with an integer
  `id` from 0 in the order of the cell index. It is the true hexagon of the larger
  cell, not the edge of its small cells.
- `src/static/NOTICE.txt`: one entry for both files. The script writes only its
  own entry.
- `src/tracker/reference/gnss_cells.json`: the names of the two files, `cells`,
  the H3 index of each small feature in the order of its id, `coarse_cells`, the
  same for the larger ones, and `coarse_of`, the id of the larger cell of each
  small cell. These lists are the one home of the order: the app reads the ids
  from them and the guard of the data run looks the cells up in them.

The output depends on the `h3` version only, so a new run gives the same file.

Usage (from the repository root):
    uv run python scripts/make_gnss_cells.py
"""

import logging
from pathlib import Path
from typing import Any

import h3

from tracker.display.static_files import hashed_name, serialize, write_static
from tracker.gnss_cells import TABLE_PATH
from tracker.paths import STATIC_DIR
from tracker.sources.stanford import centre_in_box

logger = logging.getLogger(__name__)

RESOLUTION = 4
COARSE_RESOLUTION = 3
DECIMALS = 4
FILE_PREFIX = "gnss-cells-"
COARSE_PREFIX = "gnss-cells-r3-"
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


def coarse_cells(cells: list[str]) -> list[str]:
    """The cells of the larger resolution that hold the cells, by cell index."""
    parents = {h3.cell_to_parent(cell, COARSE_RESOLUTION) for cell in cells}
    return sorted(parents, key=h3.str_to_int)


def collection(cells: list[str]) -> bytes:
    """The shapes of the cells as GeoJSON, with the final newline of the file."""
    features = [feature(i, cell) for i, cell in enumerate(cells)]
    # The end-of-file hook of pre-commit adds a final newline; the hash must cover it.
    return serialize({"type": "FeatureCollection", "features": features}) + b"\n"


def write_cells(cells: list[str], static_dir: Path, table_path: Path) -> dict[str, Any]:
    """Write the two shapes files, the notice and the table.

    Args:
        cells: The H3 cells of the small resolution, in the order of their ids.
        static_dir: The folder of the static files.
        table_path: The reference JSON.

    Returns:
        The table that was written.
    """
    coarse = coarse_cells(cells)
    coarse_id = {cell: i for i, cell in enumerate(coarse)}
    content = collection(cells)
    coarse_content = collection(coarse)
    name = hashed_name(content, FILE_PREFIX, ".geojson")
    coarse_name = hashed_name(coarse_content, COARSE_PREFIX, ".geojson")
    entry = (
        f"{name},\n{coarse_name}:\n"
        f"the shapes of the {len(cells)} H3 cells of resolution {RESOLUTION} whose centre is\n"
        f"in the box of the data, and of the {len(coarse)} cells of resolution "
        f"{COARSE_RESOLUTION} that hold them.\n"
        "They hold the H3 grid of the box and no data of the source.\n"
        f"Source: made for this project with h3 {h3.__version__}.\n"
        f"Licence: {LICENCE}\n"
        "Made again with: uv run python scripts/make_gnss_cells.py\n"
    )
    table = {
        "file": name,
        "cells": cells,
        "coarse_file": coarse_name,
        "coarse_cells": coarse,
        "coarse_of": [
            coarse_id[h3.cell_to_parent(cell, COARSE_RESOLUTION)] for cell in cells
        ],
    }
    write_static(
        static_dir,
        FILE_PREFIX,
        ".geojson",
        {name: content, coarse_name: coarse_content},
        entry,
        table_path,
        table,
    )
    return table


def main() -> None:
    """Make the shapes of the cells of the box."""
    logging.basicConfig(level=logging.INFO)
    table = write_cells(cells_in_box(), STATIC_DIR, TABLE_PATH)
    logger.info("wrote %s and %s", table["file"], table["coarse_file"])


if __name__ == "__main__":
    main()
