"""The contract between the script that makes the GNSS cell shapes and its readers.

The script `scripts/make_gnss_cells.py` writes the table, and the data run and
the app read it, so each imports its shared names from here. The module is in
the kernel because both layers need it, and it reads no file at import.
"""

import json
from pathlib import Path
from typing import Any

TABLE_PATH = Path(__file__).parent / "reference" / "gnss_cells.json"
"""The table of the cells of both sizes. `read_table` lists its keys."""


def read_table(path: Path = TABLE_PATH) -> dict[str, Any]:
    """Read the table of the cells.

    Args:
        path: The table file.

    Returns:
        The table. For the small cells (about 45 km), `file` is the name of the
        shapes file, and `cells` the H3 index of each shape, in the order of its
        id. For the larger cells (about 120 km), `coarse_file` and `coarse_cells`
        are the same. `coarse_of` is the id of the larger cell of each small cell,
        in the order of `cells`.
    """
    table: dict[str, Any] = json.loads(path.read_text())
    return table


def cell_ids(path: Path = TABLE_PATH) -> dict[str, int]:
    """The id of each small cell in its shapes file, by its H3 index."""
    return {cell: i for i, cell in enumerate(read_table(path)["cells"])}
