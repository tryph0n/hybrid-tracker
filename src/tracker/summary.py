"""The run summary: the Markdown file that a CI run shows on its page."""

import logging
import os
from collections.abc import Mapping, Sequence

logger = logging.getLogger(__name__)

SUMMARY_VAR = "GITHUB_STEP_SUMMARY"


def section(title: str, lines: Sequence[str]) -> str:
    """One section of the run summary: a `###` title, a blank line, the lines, a final newline.

    Args:
        title: The title, without the `###`.
        lines: The lines of the section; an empty string is a blank line.
    """
    return "\n".join([f"### {title}", "", *lines, ""])


def write_summary(markdown: str, env: Mapping[str, str] | None = None) -> None:
    """Append the Markdown to the run summary file, or log it when there is none."""
    env = os.environ if env is None else env
    path = env.get(SUMMARY_VAR)
    if path:
        with open(path, "a", encoding="utf-8") as summary:
            summary.write(markdown)
    else:
        logger.info("%s", markdown)
