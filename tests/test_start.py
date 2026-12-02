"""The entry of the image warms the process without delaying or breaking the start."""

import asyncio
import importlib.util
import logging
import threading

from conftest import ROOT

from tracker import hub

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


def test_a_warm_up_that_raises_logs_a_warning_and_the_lifespan_still_runs(
    monkeypatch, caplog
):
    def failing_load(revision, fallback):
        raise FileNotFoundError("no snapshot")

    monkeypatch.setattr(start, "load_published", failing_load)
    with caplog.at_level(logging.INFO, logger="start"):
        run_lifespan()
        for thread in threading.enumerate():
            if thread.name == "warm-up":
                thread.join(timeout=10)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "Warm-up failed" in warnings[0].getMessage()
    assert not [r for r in caplog.records if "Warm-up done" in r.getMessage()]


def test_the_warm_up_loads_the_configured_revision_and_logs_its_end(
    monkeypatch, caplog, tmp_path
):
    monkeypatch.setenv(hub.REVISION_VARIABLE, "v9.9.9")
    monkeypatch.setenv(hub.SNAPSHOT_VARIABLE, str(tmp_path))
    seen = []
    monkeypatch.setattr(start, "load_published", lambda *args: seen.append(args))
    with caplog.at_level(logging.INFO, logger="start"):
        start.warm_up()
    assert seen == [("v9.9.9", tmp_path)]
    assert any("Warm-up done in" in r.getMessage() for r in caplog.records)


def test_the_image_starts_through_the_entry_with_the_same_port_and_address():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    line = next(x for x in dockerfile.splitlines() if x.startswith("ENTRYPOINT"))
    for part in (
        '"src/start.py"',
        '"--server.port=8501"',
        '"--server.address=0.0.0.0"',
        '"--server.fileWatcherType=none"',
    ):
        assert part in line


def test_the_warm_up_names_only_modules_that_exist():
    for name in start.DASHBOARD_MODULES:
        assert importlib.util.find_spec(name) is not None, name
