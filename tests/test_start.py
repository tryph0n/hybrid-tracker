"""The entry of the image warms the process without delaying or breaking the start."""

import ast
import asyncio
import importlib.util
import logging
import sys
import threading

import pytest
from conftest import ROOT

from tracker.display import hub

spec = importlib.util.spec_from_file_location("start", ROOT / "src" / "start.py")
start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(start)


def run_lifespan(on_inside=None):
    async def scenario():
        async with start.lifespan(start.app):
            if on_inside:
                on_inside()

    asyncio.run(scenario())


def test_the_lifespan_yields_before_the_warm_up_ends_and_runs_it_once(monkeypatch):
    began = threading.Event()
    release = threading.Event()
    ended = threading.Event()
    calls = []

    def slow_warm_up():
        calls.append(1)
        began.set()
        release.wait(timeout=10)
        ended.set()

    monkeypatch.setattr(start, "warm_up", slow_warm_up)

    def inside():
        assert began.wait(timeout=10)
        assert not ended.is_set()

    run_lifespan(inside)
    release.set()
    assert ended.wait(timeout=10)
    assert calls == [1]


def test_a_warm_up_that_raises_logs_one_warning_and_no_end(monkeypatch, caplog):
    def failing_load(revision, fallback):
        raise FileNotFoundError("no snapshot")

    monkeypatch.setattr(start, "load_published", failing_load)
    with caplog.at_level(logging.INFO, logger="start"):
        start.warm_up()
    assert [r for r in caplog.record_tuples if r[0] == "start"] == [
        (
            "start",
            logging.WARNING,
            "Warm-up failed, the first session loads as before",
        )
    ]


def test_the_warm_up_loads_the_configured_revision_and_logs_its_end(
    monkeypatch, caplog, tmp_path
):
    monkeypatch.setenv(hub.REVISION_VARIABLE, "v9.9.9")
    monkeypatch.setenv(hub.SNAPSHOT_VARIABLE, str(tmp_path))
    seen = []
    monkeypatch.setattr(
        start,
        "load_published",
        lambda revision, fallback: seen.append((revision, fallback)),
    )
    with caplog.at_level(logging.INFO, logger="start"):
        start.warm_up()
    assert seen == [("v9.9.9", tmp_path)]
    assert any("Warm-up done in" in r.getMessage() for r in caplog.records)


def is_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


def module_level_imports(source: str) -> set[str]:
    """The non-standard-library modules that a source loads when it is imported."""
    names = set()
    pending = list(ast.parse(source).body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                full = f"{node.module}.{alias.name}"
                names.add(full if is_module(full) else node.module)
        elif not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            pending.extend(ast.iter_child_nodes(node))
    return {name for name in names if name.split(".")[0] not in sys.stdlib_module_names}


def unlisted_modules(source: str, entry_source: str) -> set[str]:
    """The modules that a page loads and that the warm-up list does not name."""
    return (
        module_level_imports(source)
        - set(start.DASHBOARD_MODULES)
        - module_level_imports(entry_source)
    )


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import plotly.express as px", {"plotly.express"}),
        ("from tracker.display import views", {"tracker.display.views"}),
        ("from tracker.display.views import Filters", {"tracker.display.views"}),
        ("from tracker.sources import SOURCES", {"tracker.sources"}),
        ("import json", set()),
        ("def show():\n    import plotly.express", set()),
    ],
    ids=[
        "import-gives-dotted-name",
        "from-import-of-module",
        "from-import-of-name-in-module",
        "from-import-of-name-in-package",
        "standard-library-skipped",
        "import-in-function-skipped",
    ],
)
def test_the_module_name_rule_of_a_module_level_import(source, expected):
    assert module_level_imports(source) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import numpy", {"numpy"}),
        ("import pandas", set()),
        ("import streamlit", set()),
    ],
    ids=["not-in-list-named", "in-list-passes", "imported-by-entry-passes"],
)
def test_the_check_names_a_module_that_the_list_does_not_hold(source, expected):
    assert unlisted_modules(source, "import streamlit") == expected


def test_the_warm_up_names_each_module_that_the_page_imports():
    entry_source = (ROOT / "src" / "start.py").read_text()
    pages = [ROOT / "src" / "streamlit_app.py", *(ROOT / "src" / "app").glob("*.py")]
    missing = {
        str(page.relative_to(ROOT)): unlisted_modules(page.read_text(), entry_source)
        for page in pages
    }
    assert missing == {str(page.relative_to(ROOT)): set() for page in pages}
