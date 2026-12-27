"""Write the coverage badge file that the front page serves.

The test run of `ci.yml` keeps `coverage.json` as an artifact. The job `Coverage
figure` of `pages.yml` downloads the artifact of the last successful run on main and
runs this script. The file is a Shields endpoint badge: the README shows it with
`img.shields.io/endpoint`, which needs no token. A missing or unreadable figure
gives the message "unknown", and the exit code stays 0, so a lost artifact never
fails a publish.

Usage (from the repository root):
    uv run --no-project python scripts/write_coverage_badge.py <coverage.json> <badge.json>
"""

import json
import logging
import math
import sys
import tomllib
from pathlib import Path

logger = logging.getLogger(__name__)

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
UNKNOWN = "unknown"


def read_percent(figure: Path) -> float | None:
    """Read the total coverage of a `coverage.json` file.

    Args:
        figure: The report that `pytest --cov-report=json` writes.

    Returns:
        The percentage of covered lines and branches, or None when the file is
        missing or has no usable total.
    """
    try:
        percent = json.loads(figure.read_text(encoding="utf-8"))["totals"][
            "percent_covered"
        ]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(percent, bool) or not isinstance(percent, (int, float)):
        return None
    return float(percent) if math.isfinite(percent) else None


def badge(percent: float | None, floor: float) -> dict[str, object]:
    """Build the Shields endpoint badge of a coverage figure.

    Args:
        percent: The total coverage, or None when no figure is known.
        floor: The `fail_under` threshold of the project.

    Returns:
        The badge: whole percent rounded down, so the badge never shows more
        than the run measured. Green from the threshold, else yellow.
    """
    if percent is None:
        return {
            "schemaVersion": 1,
            "label": "coverage",
            "message": UNKNOWN,
            "color": "lightgrey",
        }
    return {
        "schemaVersion": 1,
        "label": "coverage",
        "message": f"{math.floor(percent)}%",
        "color": "brightgreen" if percent >= floor else "yellow",
    }


def main(figure: Path, out: Path) -> None:
    """Write the badge file, with "unknown" when the figure is missing."""
    floor = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["coverage"][
        "report"
    ]["fail_under"]
    percent = read_percent(figure)
    if percent is None:
        logger.warning("No coverage figure in %s: the badge says unknown", figure)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(badge(percent, floor)) + "\n", encoding="utf-8")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
