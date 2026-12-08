"""The import layer rule of the modules of `src/tracker` (parent issue #374)."""

import ast

import pytest
from conftest import ROOT

PACKAGE = ROOT / "src" / "tracker"
KERNEL = {
    "errors",
    "clock",
    "paths",
    "layout",
    "summary",
    "schema",
    "store",
    "provenance",
    "records",
    "http",
}
ALLOWED = {
    "kernel": {"kernel"},
    "adapters": {"kernel", "adapters"},
    "registry": {"kernel", "adapters"},
    "data run": {"kernel", "adapters", "registry", "data run"},
    "display": {"kernel", "registry", "display"},
    "command line": {
        "kernel",
        "adapters",
        "registry",
        "data run",
        "display",
        "command line",
    },
}
EXCEPTIONS = {
    # The base class step of the sources removes this import (parent #374).
    ("tracker.sources.stanford", "tracker.sources"),
}


def module_names() -> set[str]:
    names = set()
    for path in PACKAGE.rglob("*.py"):
        parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
        names.add(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
    return names


def layer_of(module: str) -> str | None:
    parts = module.split(".")
    if parts == ["tracker"] or (len(parts) == 2 and parts[1] in KERNEL):
        return "kernel"
    if parts[:2] == ["tracker", "sources"]:
        return "registry" if len(parts) == 2 else "adapters"
    return {
        "reference": "adapters",
        "pipeline": "data run",
        "display": "display",
        "cli": "command line",
    }.get(parts[1])


def imported_modules(tree: ast.AST, known: set[str]) -> list[str]:
    """Internal and Streamlit modules imported anywhere in a syntax tree."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            found.append("relative")
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                name = f"{node.module}.{alias.name}"
                found.append(name if name in known else node.module)
        elif isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
    return [
        name
        for name in found
        if name == "relative" or name.split(".")[0] in {"tracker", "streamlit"}
    ]


def violations(module: str, source: str, known: set[str]) -> list[str]:
    """One message for each import that the layer rule does not allow."""
    layer = layer_of(module)
    if layer is None:
        return [f"{module} has no layer: add it to the table of #374"]
    problems = []
    for target in imported_modules(ast.parse(source), known):
        if target == "relative":
            problems.append(f"{module} uses a relative import")
        elif target.split(".")[0] == "streamlit":
            problems.append(f"{module} ({layer}) imports {target}")
        elif (module, target) in EXCEPTIONS:
            continue
        elif (target_layer := layer_of(target)) is None:
            problems.append(f"{module} imports {target}, which has no layer")
        elif target_layer not in ALLOWED[layer]:
            problems.append(f"{module} ({layer}) imports {target} ({target_layer})")
    return problems


def test_each_module_of_the_package_follows_the_layer_rule():
    known = module_names()
    problems = []
    for path in sorted(PACKAGE.rglob("*.py")):
        name = ".".join(
            path.relative_to(PACKAGE.parent).with_suffix("").parts
        ).removesuffix(".__init__")
        problems += violations(name, path.read_text(encoding="utf-8"), known)
    assert problems == []


KNOWN = {
    "tracker",
    "tracker.clock",
    "tracker.sources",
    "tracker.sources.stanford",
    "tracker.sources.leiden",
    "tracker.pipeline.ingest",
    "tracker.display.hub",
}


@pytest.mark.parametrize(
    ("module", "source", "message"),
    [
        pytest.param(
            "tracker.clock",
            "from tracker.sources import leiden",
            "tracker.clock (kernel) imports tracker.sources.leiden (adapters)",
            id="kernel-imports-adapter",
        ),
        pytest.param(
            "tracker.sources.leiden",
            "from tracker.sources import CONTEXT_TABLES",
            "tracker.sources.leiden (adapters) imports tracker.sources (registry)",
            id="adapter-imports-registry",
        ),
        pytest.param(
            "tracker.sources",
            "from tracker.pipeline import ingest",
            "tracker.sources (registry) imports tracker.pipeline.ingest (data run)",
            id="registry-imports-data-run",
        ),
        pytest.param(
            "tracker.pipeline.ingest",
            "import tracker.display.hub",
            "tracker.pipeline.ingest (data run) imports tracker.display.hub (display)",
            id="data-run-imports-display",
        ),
        pytest.param(
            "tracker.display.hub",
            "from tracker.pipeline import ingest",
            "tracker.display.hub (display) imports tracker.pipeline.ingest (data run)",
            id="display-imports-data-run",
        ),
        pytest.param(
            "tracker.display.hub",
            "def f():\n    from tracker.sources import stanford",
            "tracker.display.hub (display) imports tracker.sources.stanford (adapters)",
            id="display-imports-adapter-inside-a-function",
        ),
    ],
)
def test_an_import_that_the_layer_forbids_fails_with_both_layers(
    module, source, message
):
    assert violations(module, source, KNOWN) == [message]


@pytest.mark.parametrize(
    ("module", "source"),
    [
        pytest.param("tracker.clock", "import tracker.clock", id="kernel"),
        pytest.param(
            "tracker.sources.leiden",
            "from tracker.sources import stanford\nfrom tracker import clock",
            id="adapters",
        ),
        pytest.param(
            "tracker.sources",
            "from tracker.sources import stanford",
            id="registry",
        ),
        pytest.param(
            "tracker.pipeline.ingest",
            "from tracker.sources import CONTEXT_TABLES",
            id="data-run",
        ),
        pytest.param(
            "tracker.display.hub",
            "from tracker.sources import CONTEXT_TABLES",
            id="display",
        ),
        pytest.param(
            "tracker.cli",
            "from tracker.display import hub\nfrom tracker.pipeline import ingest",
            id="command-line",
        ),
        pytest.param(
            "tracker.sources.stanford",
            "def f():\n    from tracker.sources import CONTEXT_TABLES",
            id="listed-exception",
        ),
    ],
)
def test_an_import_that_the_layer_allows_passes(module, source):
    assert violations(module, source, KNOWN) == []


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("import streamlit", "streamlit"),
        ("import streamlit as st", "streamlit"),
        ("from streamlit import cache_data", "streamlit"),
        ("from streamlit.web import cli", "streamlit.web"),
        ("def f():\n    if True:\n        import streamlit.web", "streamlit.web"),
    ],
)
def test_a_module_that_imports_streamlit_fails(source, target):
    assert violations("tracker.cli", source, KNOWN) == [
        f"tracker.cli (command line) imports {target}"
    ]


@pytest.mark.parametrize(
    ("module", "source", "message"),
    [
        pytest.param(
            "tracker.newmodule",
            "import tracker.clock",
            "tracker.newmodule has no layer: add it to the table of #374",
            id="module-without-a-layer",
        ),
        pytest.param(
            "tracker.clock",
            "from . import errors",
            "tracker.clock uses a relative import",
            id="relative-import",
        ),
        pytest.param(
            "tracker.clock",
            "import tracker.newmodule",
            "tracker.clock imports tracker.newmodule, which has no layer",
            id="import-of-a-module-without-a-layer",
        ),
    ],
)
def test_an_unplaced_module_and_a_relative_import_fail_with_the_module_name(
    module, source, message
):
    assert violations(module, source, KNOWN) == [message]
