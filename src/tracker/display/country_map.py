"""The contract between the scripts of the countries map and the charts.

`scripts/cut_country_map.py` writes the table of the map and
`scripts/make_country_outline.py` the table of the outline file; the charts read
them, so both sides import their shared names from here. The module imports no Plotly and
reads no file at import: the script must run when the table is missing or broken.
"""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

TABLE_PATH = Path(__file__).parents[1] / "reference" / "country_map.json"
"""The table of the map: the keys `file`, `ranges` and `boxes`."""

OUTLINE_TABLE_PATH = Path(__file__).parents[1] / "reference" / "country_outline.json"
"""The table of the outline file: the key `folder`."""

SCOPE = "europe"
"""The `scope` of the `geo` subplot of the countries map."""

RESOLUTION = 110
"""The `resolution` of the `geo` subplot of the countries map, which names the outline file."""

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


def outline_name(scope: str = SCOPE, resolution: int = RESOLUTION) -> str:
    """The name of the file that plotly.js fetches for a `geo` subplot.

    plotly.js builds it from the scope and the resolution, so the file must have
    this name.

    Args:
        scope: The `scope` of the subplot.
        resolution: The `resolution` of the subplot, 110 or 50.
    """
    return f"{scope}_{resolution}m.json"


def read_outline_folder(path: Path = OUTLINE_TABLE_PATH) -> str:
    """The name of the folder of `src/static/` that holds the outline file.

    Args:
        path: The table file.
    """
    folder: str = json.loads(path.read_text())["folder"]
    return folder
