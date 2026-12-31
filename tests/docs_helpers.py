"""The parts of a page of the docs that several tests read."""

import re

from conftest import ROOT

MERMAID = re.compile(r"^```\{?mermaid\}?\n(.*?)^```$", re.MULTILINE | re.DOTALL)


def diagrams(page: str) -> list[str]:
    """The text of each Mermaid diagram of a page, in the order of the page."""
    return MERMAID.findall(page)


def named_paths(text: str) -> list[str]:
    """The paths that a text names: each piece of inline code with a slash."""
    return re.findall(r"`([^`\n]*/[^`\n]*)`", text)


def missing_paths(paths: list[str]) -> list[str]:
    """The paths that the repository does not have."""
    return [path for path in paths if not (ROOT / path).exists()]
