"""The architecture page states the layer rule of the package and names paths that exist."""

import re

import pytest
from conftest import ROOT
from test_layers import ALLOWED

PAGE = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
NODE = re.compile(r'(\w+)\["([^"]+)"\]')
ARROW = re.compile(r"(\w+) --> (\w+)")


def section(title: str) -> str:
    """The text under a second-level heading, up to the next one."""
    return PAGE.split(f"\n## {title}\n")[1].split("\n## ")[0]


def diagram() -> tuple[list[str], list[tuple[str, str]]]:
    """The layers of the diagram, and its arrows as pairs of layers.

    Raises:
        ValueError: A line is neither a node nor an arrow, so the comparison would
            miss it.
    """
    block = section("Layers").split("```mermaid\n")[1].split("```")[0]
    layers, arrows = {}, []
    for line in map(str.strip, block.splitlines()):
        if node := NODE.fullmatch(line):
            layers[node[1]] = node[2].lower()
        elif arrow := ARROW.fullmatch(line):
            arrows.append((layers[arrow[1]], layers[arrow[2]]))
        elif not line.startswith(("flowchart ", "accTitle: ")):
            raise ValueError(f"The layer diagram has a line of another kind: {line}")
    return list(layers.values()), arrows


def table() -> tuple[list[str], list[tuple[str, str]]]:
    """The layers of the table, and the pairs of its column "May import"."""
    rows = [line for line in section("Layers").splitlines() if line.startswith("| ")]
    layers, pairs = [], []
    for row in rows[2:]:
        layer, _, targets = (cell.strip().lower() for cell in row.strip("|").split("|"))
        layers.append(layer)
        if targets != "no other layer":
            pairs += [(layer, target) for target in targets.split(", ")]
    return layers, pairs


@pytest.mark.parametrize("read", [diagram, table])
def test_the_page_shows_each_layer_and_each_import_that_the_layer_rule_allows(read):
    layers, pairs = read()

    assert sorted(layers) == sorted(ALLOWED)
    assert sorted(pairs) == sorted(
        (layer, target)
        for layer, targets in ALLOWED.items()
        for target in targets - {layer}
    )


def test_each_path_of_the_codemap_exists():
    paths = re.findall(r"`([^`]*/[^`]*)`", section("Codemap"))

    assert paths
    assert [path for path in paths if not (ROOT / path).exists()] == []
