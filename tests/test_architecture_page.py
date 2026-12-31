"""The architecture page states the layer rule of the package and names paths that exist."""

import re

import pytest
from conftest import ROOT
from test_layers import ALLOWED

PAGE = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
NODE = re.compile(r'(\w+)\["([^"]+)"\]')
ARROW = re.compile(r"(\w+) --> (\w+)")
RULE = {
    (layer, target)
    for layer, targets in ALLOWED.items()
    for target in targets - {layer}
}
"""Each import between two layers that the rule allows. The table shows them all."""
MAIN_CHAIN = {
    (layer, target)
    for layer, target in RULE
    if not any((layer, step) in RULE and (step, target) in RULE for step in ALLOWED)
}
"""The allowed imports with no layer between the two. The diagram shows only these."""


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
            layers[node[1]] = node[2].split("<br>")[0].lower()
        elif arrow := ARROW.fullmatch(line):
            arrows.append((layers[arrow[1]], layers[arrow[2]]))
        elif not line.startswith(("flowchart ", "accTitle: ", "classDef ")):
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


@pytest.mark.parametrize(
    ("read", "imports"),
    [(diagram, MAIN_CHAIN), (table, RULE)],
    ids=["diagram", "table"],
)
def test_the_page_shows_each_layer_and_the_imports_of_the_layer_rule(read, imports):
    layers, pairs = read()

    assert sorted(layers) == sorted(ALLOWED)
    assert sorted(pairs) == sorted(imports)


def test_each_path_of_the_codemap_exists():
    paths = re.findall(r"`([^`]*/[^`]*)`", section("Codemap"))

    assert paths
    assert [path for path in paths if not (ROOT / path).exists()] == []
