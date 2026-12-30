"""The plotly.js file that the app serves to the points map.

The file is a copy of the script of the installed `plotly` package, so the figure
and the script have the same version. It is not in the repository: the image build
writes it (`python -m tracker.display.plotly_file`), and a local start writes it on
the first call of `ensure_plotly_js`. Its name holds a hash of its content, because
the static route of Streamlit sets no cache header and a new script must never come
from an old copy in a browser.

Module of the points map: `src/app/points_map.py` is the one module that reads the
name and draws the map with the file (see record 0005, "Custom CSS").
"""

import logging
from functools import cache
from pathlib import Path
from uuid import uuid4

from plotly.offline import get_plotlyjs, get_plotlyjs_version

from tracker.display.static_files import hashed_name
from tracker.paths import STATIC_DIR

logger = logging.getLogger(__name__)

FILE_PREFIX = "plotly-"
"""The start of the name of the file: also the start of the old files that go."""

FILE_SUFFIX = ".min.js"
"""The end of the name of the file."""

PLOTLY_JS_VERSION: str = get_plotlyjs_version()
"""The version of plotly.js in the file, by which a script knows the library."""


def _plotly_js() -> bytes:
    """The script of the installed `plotly` package, as bytes (about 4.8 MB, not kept)."""
    return str(get_plotlyjs()).encode("utf-8")


@cache
def plotly_js_name() -> str:
    """The name of the file, for example `plotly-0123456789ab.min.js`.

    The name comes from the installed package alone: it reads no file, so a
    process that serves a read-only folder finds the same name as the build. The
    name is kept, not the 4.8 MB of the script.
    """
    return hashed_name(_plotly_js(), FILE_PREFIX, FILE_SUFFIX)


def ensure_plotly_js(static_dir: Path = STATIC_DIR) -> str:
    """Write the file in the static folder when it is not there, and return its name.

    A file that has the name of the current script is the current script, so the
    call writes nothing when it exists (a read-only folder then works). Else the
    script goes into a temporary file of the same folder, which `Path.replace`
    puts in place in one step: a reader, a second thread or a second process
    never sees half a file, and all write the same bytes. Then the files of an
    earlier version are removed.

    Args:
        static_dir: The folder that Streamlit serves.

    Returns:
        The name of the file, the same as `plotly_js_name`.

    Raises:
        OSError: When the file is missing and the folder cannot be written.
    """
    name = plotly_js_name()
    path = static_dir / name
    if path.is_file():
        return name
    temporary = static_dir / f"{name}.{uuid4().hex}.tmp"
    try:
        temporary.write_bytes(_plotly_js())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    for old in static_dir.glob(f"{FILE_PREFIX}*{FILE_SUFFIX}"):
        if old.name != name:
            old.unlink(missing_ok=True)
    logger.info("Wrote %s", path)
    return name


def main() -> None:
    """Write the file in `src/static/` and print its name."""
    print(ensure_plotly_js())


if __name__ == "__main__":
    main()
