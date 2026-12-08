"""The entry of the image warms the process without delaying or breaking the start."""

import ast
import asyncio
import importlib.util
import logging
import sys
import threading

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
    assert caplog.record_tuples == [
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


def imported_modules(path) -> set[str]:
    """The names of the modules that a file imports, standard library left out."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
    return {name for name in names if name.split(".")[0] not in sys.stdlib_module_names}


def test_the_warm_up_imports_the_modules_that_the_app_imports():
    app = imported_modules(ROOT / "src" / "streamlit_app.py")
    entry = imported_modules(ROOT / "src" / "start.py")
    assert set(start.DASHBOARD_MODULES) == app - entry
