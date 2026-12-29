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
import os
import tempfile
import time
from functools import cache
from pathlib import Path

from plotly.offline import get_plotlyjs

from tracker.display.static_files import hashed_name
from tracker.paths import STATIC_DIR

logger = logging.getLogger(__name__)

FILE_PREFIX = "plotly-"
"""The start of the name of the file: also the start of the old files that go."""

FILE_SUFFIX = ".min.js"
"""The end of the name of the file."""

TEMP_SUFFIX = ".tmp"
"""The end of the name of a file that is being written."""

TEMP_MAX_AGE = 3600.0
"""Seconds after which a temporary file of a stopped write is removed."""


@cache
def plotly_js() -> bytes:
    """The script of the installed `plotly` package, as bytes."""
    return str(get_plotlyjs()).encode("utf-8")


def plotly_js_name() -> str:
    """The name of the file, for example `plotly-0123456789ab.min.js`.

    The name comes from the installed package alone: it reads no file, so a
    process that serves a read-only folder finds the same name as the build.
    """
    return hashed_name(plotly_js(), FILE_PREFIX, FILE_SUFFIX)


def ensure_plotly_js(static_dir: Path = STATIC_DIR) -> str:
    """Write the file in the static folder when it is not there, and return its name.

    A file that has the name of the current script is the current script, so the
    call writes nothing when it exists (a read-only folder then works). Else the
    script goes into a temporary file of the same folder, which `os.replace` puts
    in place in one step: a reader and a second process that starts at the same
    time never see half a file, and both write the same bytes. Then the files of
    an earlier version and the temporary files of a stopped write are removed.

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
    static_dir.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=name + ".", suffix=TEMP_SUFFIX, dir=static_dir
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(plotly_js())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    _remove_old(static_dir, name)
    logger.info("Wrote %s", path)
    return name


def _remove_old(static_dir: Path, name: str) -> None:
    """Remove the files of an earlier version and the old temporary files."""
    now = time.time()
    for old in static_dir.glob(f"{FILE_PREFIX}*"):
        if old.name == name:
            continue
        if old.name.endswith(TEMP_SUFFIX):
            if now - old.stat().st_mtime < TEMP_MAX_AGE:
                continue
        elif not old.name.endswith(FILE_SUFFIX):
            continue
        old.unlink(missing_ok=True)


def main() -> None:
    """Write the file in `src/static/` and print its name."""
    print(ensure_plotly_js())


if __name__ == "__main__":
    main()
