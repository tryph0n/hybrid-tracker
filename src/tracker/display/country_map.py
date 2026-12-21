"""The contract between the script that cuts the country map and the charts.

The script `scripts/cut_country_map.py` writes the table and the charts read it,
so both import their shared names from here. The module imports no Plotly and
reads no file at import: the script must run when the table is missing or broken.
"""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

TABLE_PATH = Path(__file__).parents[1] / "reference" / "country_map.json"
"""The table of the map: the keys `file`, `ranges` and `boxes`."""

CODE_FIELD = "ISO_A2_EH"
"""The property of each shape of the map file that holds its code."""

FEATURE_KEY = f"properties.{CODE_FIELD}"
"""The key that gives the code of a shape to Plotly (`featureidkey`)."""

Box = tuple[float, float, float, float]
"""West, south, east and north edges, in degrees."""


def read_table(path: Path = TABLE_PATH) -> dict[str, Any]:
    """Read the table of the map.

    Args:
        path: The table file.

    Returns:
        The table, with the keys `file`, `ranges` and `boxes`.
    """
    table: dict[str, Any] = json.loads(path.read_text())
    return table


def union(boxes: Iterable[Box]) -> Box:
    """The smallest box that holds all the given boxes.

    Args:
        boxes: At least one box.

    Returns:
        The box (west, south, east, north) of the union.

    Raises:
        ValueError: When `boxes` is empty.
    """
    west, south, east, north = zip(*boxes, strict=True)
    return min(west), min(south), max(east), max(north)
