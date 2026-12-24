"""The entry of the image warms the process without delaying or breaking the start."""

import ast
import asyncio
import gc
import importlib.util
import logging
import sys
import threading

import pytest
import streamlit as st
from conftest import APP, REVISION, ROOT
from streamlit.testing.v1 import AppTest
from test_app import built_figures, table_runs  # noqa: F401 (fixtures)

from app import activity, cache
from tracker.display import hub

spec = importlib.util.spec_from_file_location("start", ROOT / "src" / "start.py")
start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(start)


@pytest.fixture(autouse=True)
def clear_streamlit_cache():
    """The warm-up fills the caches of the process: each test starts and leaves with none."""
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


@pytest.fixture(autouse=True)
def undo_the_freeze():
    """A freeze keeps its objects until the process ends: each test undoes its own."""
    yield
    gc.unfreeze()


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
    def failing_load(revision, fallback, last=None):
        raise FileNotFoundError("no snapshot")

    monkeypatch.setattr(cache, "load_published", failing_load)
    with caplog.at_level(logging.INFO, logger="start"):
        start.warm_up()
    assert [r for r in caplog.record_tuples if r[0] == "start"] == [
        (
            "start",
            logging.WARNING,
            "Warm-up failed, the first session loads as before",
        )
    ]


def test_a_warm_up_that_ends_collects_then_freezes_once_and_a_failed_one_does_not(
    monkeypatch, sample_data_dir, hub_fetches
):
    calls = []
    collect, freeze = gc.collect, gc.freeze

    def recording_collect(*args):
        calls.append("collect")
        return collect(*args)

    def recording_freeze():
        calls.append("freeze")
        freeze()

    monkeypatch.setattr(gc, "collect", recording_collect)
    monkeypatch.setattr(gc, "freeze", recording_freeze)
    gc.unfreeze()
    start.warm_up()
    assert calls[-2:] == ["collect", "freeze"]
    assert calls.count("freeze") == 1
    assert gc.get_freeze_count() > 0
    gc.unfreeze()

    def failing_load(revision, fallback, last=None):
        raise FileNotFoundError("no snapshot")

    monkeypatch.setattr(cache, "load_published", failing_load)
    st.cache_resource.clear()
    calls.clear()
    start.warm_up()
    assert "freeze" not in calls
    assert gc.get_freeze_count() == 0


def test_the_warm_up_loads_the_configured_revision_and_logs_its_end(
    monkeypatch, caplog, tmp_path, sample_data_dir, hub_fetches
):
    monkeypatch.setenv(hub.REVISION_VARIABLE, "v9.9.9")
    monkeypatch.setenv(hub.SNAPSHOT_VARIABLE, str(tmp_path))
    seen = []
    load_published = hub.load_published

    def recording_load(revision, fallback, last=None):
        seen.append((revision, fallback))
        return load_published(revision, fallback, last)

    monkeypatch.setattr(cache, "load_published", recording_load)
    with caplog.at_level(logging.INFO, logger="start"):
        start.warm_up()
    assert seen == [("v9.9.9", tmp_path)]
    assert any("Warm-up done in" in r.getMessage() for r in caplog.records)


def test_after_the_warm_up_a_first_session_of_each_language_and_theme_builds_nothing(
    sample_data_dir,
    labels_catalogue,
    hub_fetches,
    table_runs,  # noqa: F811
    built_figures,  # noqa: F811
    derived_runs,
):
    start.warm_up()
    warmed = (
        len(hub_fetches),
        len(table_runs),
        len(derived_runs["where_split"]),
        len(derived_runs["state_panels"]),
        len(derived_runs["no_state_named"]),
        len(derived_runs["top_states"]),
        built_figures["timeline"],
        built_figures["domain_mix"],
    )
    assert warmed == (1, 2, 2, 2, 2, 2, 4, 4)
    for code, domain in [("en", "Air"), ("fr", "Aerien")]:
        for theme in ("light", "dark"):
            at = AppTest.from_file(str(APP), default_timeout=30)
            at.query_params["lang"] = code
            at.context["theme"] = theme
            at.run()
            assert not at.exception, [error.value for error in at.exception]
            assert at.session_state["view"].language == code
            assert domain in at.multiselect(key="domains").options
    assert (
        len(hub_fetches),
        len(table_runs),
        len(derived_runs["where_split"]),
        len(derived_runs["state_panels"]),
        len(derived_runs["no_state_named"]),
        len(derived_runs["top_states"]),
        built_figures["timeline"],
        built_figures["domain_mix"],
    ) == warmed
    assert hub_fetches == [hub.configured_revision()]
    assert (
        cache.prepared_events(None, REVISION, "fr")["domain_label"]
        .isin(["Aerien"])
        .any()
    )


def is_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


def is_type_checking(test: ast.expr) -> bool:
    """Whether an `if` test is `TYPE_CHECKING`, whose imports run only for the type check."""
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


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
        elif isinstance(node, ast.If) and is_type_checking(node.test):
            pending.extend(node.orelse)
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
        ("if TYPE_CHECKING:\n    import plotly.express", set()),
    ],
    ids=[
        "import-gives-dotted-name",
        "from-import-of-module",
        "from-import-of-name-in-module",
        "from-import-of-name-in-package",
        "standard-library-skipped",
        "import-in-function-skipped",
        "type-checking-import-skipped",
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


def start_warm_up_in_a_thread():
    thread = threading.Thread(target=start.warm_up, daemon=True)
    thread.start()
    return thread


def test_a_warm_up_starts_no_step_while_a_visitor_runs_and_goes_on_when_it_ends(
    monkeypatch, sample_data_dir, hub_fetches
):
    steps = []
    visitor = activity.session_run()
    arrived = threading.Event()
    next_step = threading.Event()
    where_split_of, top_states_of = cache.where_split_of, cache.top_states_of

    def split_then_visitor_arrives(*args):
        steps.append("split")
        result = where_split_of(*args)
        visitor.__enter__()
        arrived.set()
        return result

    def top_states(*args):
        steps.append("top")
        next_step.set()
        return top_states_of(*args)

    monkeypatch.setattr(cache, "where_split_of", split_then_visitor_arrives)
    monkeypatch.setattr(cache, "top_states_of", top_states)
    thread = start_warm_up_in_a_thread()
    assert arrived.wait(timeout=30)
    assert not next_step.wait(timeout=0.3)
    assert steps == ["split"]
    visitor.__exit__(None, None, None)
    thread.join(timeout=60)
    assert not thread.is_alive()
    assert steps[:2] == ["split", "top"]
    assert gc.get_freeze_count() > 0


def test_a_warm_up_does_not_freeze_while_a_visitor_runs(monkeypatch):
    from app import warmup

    visitor = activity.session_run()
    arrived = threading.Event()

    def fill_then_visitor_arrives():
        visitor.__enter__()
        arrived.set()

    monkeypatch.setattr(warmup, "fill_default_page", fill_then_visitor_arrives)
    gc.unfreeze()
    thread = start_warm_up_in_a_thread()
    assert arrived.wait(timeout=30)
    thread.join(timeout=0.3)
    assert thread.is_alive()
    assert gc.get_freeze_count() == 0
    visitor.__exit__(None, None, None)
    thread.join(timeout=60)
    assert not thread.is_alive()
    assert gc.get_freeze_count() > 0
