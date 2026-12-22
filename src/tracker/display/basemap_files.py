"""The contract between the script that makes the basemap style files and the map.

`scripts/make_basemap_styles.py` writes the table and the map reads it, so both
import their shared names from here. The module reads no file at import: the
script must run when the table is missing or broken.
"""

import json
from pathlib import Path

TABLE_PATH = Path(__file__).parents[1] / "reference" / "basemap.json"
"""The table of the style files: the key `files`, by theme, then by language."""

THEMES = ("light", "dark")
"""The themes of the map, as the keys of the table."""

FILE_PREFIX = "basemap-"
"""The start of the name of each style file."""


def read_files(path: Path = TABLE_PATH) -> dict[str, dict[str, str]]:
    """Read the names of the style files.

    Args:
        path: The table file.

    Returns:
        The file name for each theme and each language code.
    """
    files: dict[str, dict[str, str]] = json.loads(path.read_text())["files"]
    return files
