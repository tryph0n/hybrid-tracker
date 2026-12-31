"""The page Diagrams shows every diagram of the docs, and names files that exist."""

import re

from conftest import ROOT
from docs_helpers import diagrams, missing_paths, named_paths

DOCS = ROOT / "docs"
PAGE = (DOCS / "diagrams.md").read_text(encoding="utf-8")
INCLUDE = re.compile(
    r"^```\{include\} (\S+)\n:start-after: (.+)\n:end-before: (.+)\n```$", re.MULTILINE
)


def shown_diagrams() -> list[str]:
    """The diagrams of the parts that the page includes from other pages."""
    shown = []
    for name, start, end in INCLUDE.findall(PAGE):
        text = (DOCS / name).read_text(encoding="utf-8")
        shown += diagrams(text.split(start)[1].split(end)[0])
    return shown


def test_the_page_shows_each_diagram_of_the_docs_and_each_one_is_written_once():
    pages = [path for path in DOCS.rglob("*.md") if "_build" not in path.parts]
    written = [text for path in pages for text in diagrams(path.read_text("utf-8"))]

    assert written
    assert sorted(shown_diagrams()) == sorted(written)


def test_each_file_that_the_page_names_exists():
    paths = named_paths(PAGE)

    assert paths
    assert missing_paths(paths) == []
