"""Write the coverage badge file that the front page serves.

The test run of `ci.yml` keeps `coverage.json` as an artifact. The job of `pages.yml`
that builds the site downloads the artifact of the last successful push run on main
and runs this script. The file is a Shields endpoint badge: the README shows it with
`img.shields.io/endpoint`, which needs no token. A missing or unreadable figure gives
the message "unknown", and the exit code stays 0.

A run of `ci.yml` is successful only when the coverage passes `fail_under`, so the
badge has one colour for a figure and grey for none.

Usage (from the repository root):
    uv run --no-sync python scripts/write_coverage_badge.py <coverage.json> <badge.json>
"""

import json
import logging
import math
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def message(figure: Path) -> str | None:
    """Read the total coverage of a `coverage.json` file.

    Args:
        figure: The report that `pytest --cov-report=json` writes.

    Returns:
        The whole percent, rounded down so the badge never shows more than the run
        measured, or None when the file is missing or has no usable total.
    """
    try:
        percent = json.loads(figure.read_text(encoding="utf-8"))["totals"][
            "percent_covered"
        ]
        return f"{math.floor(percent)}%"
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def main(figure: Path, out: Path) -> None:
    """Write the badge file, with "unknown" when the figure is missing."""
    text = message(figure)
    if text is None:
        logger.warning("No coverage figure in %s: the badge says unknown", figure)
    badge = {
        "schemaVersion": 1,
        "label": "coverage",
        "message": text or "unknown",
        "color": "brightgreen" if text else "lightgrey",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(badge) + "\n", encoding="utf-8")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
