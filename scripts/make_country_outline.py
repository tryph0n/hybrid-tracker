"""Make the outline file that plotly.js fetches for the countries map.

A trace of the countries map has a `locationmode`, so plotly.js fetches the
outline file of the scope and the resolution of its `geo` subplot
(`europe_110m.json`), from `https://cdn.plot.ly/un/` unless the config of the
chart gives another address. The map draws its shapes from the country file of
the project and hides every base layer (`geo.visible` is false), so plotly.js
reads no object of the outline. The file is an empty topology that holds each
object that plotly.js may ask for, with no geometry. The script writes:

- `src/static/topojson-<hash>/<scope>_<resolution>m.json`: the file, where
  `<hash>` is the first 12 hex digits of the SHA-256 of its content. plotly.js
  fixes the name of the file, so the hash is in the name of the folder. The
  script removes the other `topojson-*` folders.
- `src/static/NOTICE.txt`: its entry. The script writes only its own entry.
- `src/tracker/reference/country_outline.json`: the name of the folder.

The output depends on this script only, so a new run gives the same file.

Usage (from the repository root):
    uv run python scripts/make_country_outline.py
"""

import logging
import shutil
from pathlib import Path

from tracker.display.country_map import OUTLINE_TABLE_PATH, outline_name
from tracker.display.static_files import hashed_name, merge_notice, serialize
from tracker.paths import STATIC_DIR

logger = logging.getLogger(__name__)

FOLDER_PREFIX = "topojson-"
LAYERS = ("land", "ocean", "lakes", "rivers", "countries", "subunits", "coastlines")
"""The objects that plotly.js reads for its base layers."""


def write_outline(static_dir: Path, table_path: Path) -> str:
    """Write the outline file, the notice and the table.

    Args:
        static_dir: The folder of the static files.
        table_path: The reference JSON.

    Returns:
        The name of the folder of the outline file.
    """
    empty = {"type": "GeometryCollection", "geometries": []}
    topology = {"type": "Topology", "objects": dict.fromkeys(LAYERS, empty), "arcs": []}
    # The end-of-file hook of pre-commit adds a final newline; the hash must cover it.
    content = serialize(topology) + b"\n"
    folder = hashed_name(content, FOLDER_PREFIX, "")
    notice_path = static_dir / "NOTICE.txt"
    old_notice = notice_path.read_text() if notice_path.exists() else None
    notice = merge_notice(
        old_notice,
        f"{folder}/{outline_name()}: an empty topology for plotly.js, which fetches it\n"
        "for the countries map and reads no shape from it. It holds the object of\n"
        "each base layer, with no geometry, and no geodata.\n"
        "Source: made for this project.\n"
        "Licence: Apache 2.0, the licence of the code.\n"
        "Made again with: uv run python scripts/make_country_outline.py\n",
        FOLDER_PREFIX,
    )
    static_dir.mkdir(parents=True, exist_ok=True)
    for old in static_dir.glob(f"{FOLDER_PREFIX}*"):
        shutil.rmtree(old)
    (static_dir / folder).mkdir()
    (static_dir / folder / outline_name()).write_bytes(content)
    notice_path.write_text(notice)
    table_path.write_bytes(serialize({"folder": folder}) + b"\n")
    return folder


def main() -> None:
    """Make the outline file of the countries map."""
    logging.basicConfig(level=logging.INFO)
    logger.info("wrote %s", write_outline(STATIC_DIR, OUTLINE_TABLE_PATH))


if __name__ == "__main__":
    main()
