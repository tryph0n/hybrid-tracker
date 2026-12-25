"""The `tracker` command: how it ends on a known problem and on a bug."""

import ast
import json
import os
import pathlib
import shlex
import subprocess
import sys
from unittest.mock import create_autospec

import pytest
import yaml

import tracker
from tracker import cli
from tracker.display import hub, site
from tracker.pipeline import alerts, build, publish

RUN = "import sys; from tracker.cli import main; main(sys.argv[1:])"


def run_command(args, env_extra):
    return subprocess.run(
        [sys.executable, "-c", RUN, *args],
        capture_output=True,
        text=True,
        env={**os.environ, **env_extra},
        check=False,
    )


def test_a_known_problem_prints_only_its_message(tmp_path):
    result = run_command(
        ["build", "--out", str(tmp_path / "out")],
        {"TRACKER_STORE": "local", "TRACKER_STORE_DIR": str(tmp_path / "store")},
    )

    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert result.stderr.strip().splitlines()[-1] == (
        "No source has a clean table, run `tracker ingest`"
    )


def test_a_wrong_store_setting_becomes_a_system_exit_with_its_message(monkeypatch):
    monkeypatch.setenv("TRACKER_STORE", "bogus")

    with pytest.raises(SystemExit, match="TRACKER_STORE must be 'local' or 'hf'"):
        cli.main(["build"])


def test_an_unexpected_error_keeps_its_traceback(tmp_path, monkeypatch):
    def fail(store, out):
        raise RuntimeError("a bug")

    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(tmp_path / "store"))
    monkeypatch.setattr(build, "build", fail)
    with pytest.raises(RuntimeError, match="a bug"):
        cli.main(["build", "--out", str(tmp_path)])


def test_a_library_error_keeps_its_traceback(tmp_path, monkeypatch):
    store = tmp_path / "store"
    manifest = store / "raw" / "eodi" / "2026" / "01" / "manifest.jsonl"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{bad\n")
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(store))

    with pytest.raises(json.JSONDecodeError):
        cli.main(["rebuild", "eodi"])


INTERNAL_CHECKS = {
    # Fails only through a bug: every caller passes a native id or a key.
    ("schema.py", "make_event_id"),
    # Fails only through a bug: the family comes from the SOURCES registry.
    ("build.py", "load_clean"),
}


def bare_value_errors():
    source = pathlib.Path(tracker.__file__).parent
    found = set()
    for path in sorted(source.rglob("*.py")):
        tree = ast.parse(path.read_text())
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.Raise) and node.exc is not None:
                    call = node.exc
                    target = call.func if isinstance(call, ast.Call) else call
                    if isinstance(target, ast.Name) and target.id == "ValueError":
                        found.add((path.name, function.name))
    return found


def test_only_the_internal_checks_raise_a_bare_value_error():
    assert bare_value_errors() == INTERNAL_CHECKS


def test_publish_runs_one_family_with_the_build_folder(monkeypatch, tmp_path):
    run = create_autospec(publish.run)
    monkeypatch.setattr(cli.publish, "run", run)

    cli.main(["publish", "nc", "--build", str(tmp_path)])

    run.assert_called_once_with("nc", tmp_path)


def test_site_builds_the_page_from_the_hub_read_of_the_configured_revision(
    monkeypatch, tmp_path
):
    published = object()
    read_exact = create_autospec(hub.read_exact, return_value=published)
    build_site = create_autospec(site.build_site)
    monkeypatch.setenv(hub.REVISION_VARIABLE, "v2.1.0")
    monkeypatch.setattr(cli.hub, "read_exact", read_exact)
    monkeypatch.setattr(cli.site, "build_site", build_site)

    cli.main(["site", "--out", str(tmp_path / "out")])

    read_exact.assert_called_once_with("v2.1.0")
    build_site.assert_called_once_with(published, tmp_path / "out")


def test_site_exits_with_the_message_and_writes_no_page_when_the_hub_cannot_be_read(
    monkeypatch, tmp_path
):
    def refuse(revision):
        raise ConnectionError("no network")

    monkeypatch.delenv(hub.REVISION_VARIABLE, raising=False)
    monkeypatch.setattr(hub, "fetch", refuse)

    with pytest.raises(SystemExit) as stopped:
        cli.main(["site", "--out", str(tmp_path / "out")])

    assert str(stopped.value) == (
        f"Could not read the events of {hub.REPO_ID} at main: no network"
    )
    assert not (tmp_path / "out").exists()


def fake_gh(monkeypatch):
    calls = []

    def run(arguments):
        calls.append(list(arguments))
        return "[]" if list(arguments)[:2] == ["issue", "list"] else ""

    fake = create_autospec(alerts.run_gh, side_effect=run)
    monkeypatch.setattr(alerts, "run_gh", fake)
    return calls


def test_alerts_opens_one_issue_for_a_source_with_a_cause(monkeypatch, tmp_path):
    calls = fake_gh(monkeypatch)
    found = tmp_path / "alerts.json"
    entry = {"causes": [{"cause": "stale", "at": None}], "download_error": None}
    found.write_text(json.dumps({"eodi": entry}), encoding="utf-8")

    cli.main(["alerts", "--alerts", str(found), "--run-url", "https://example.org/1"])

    created = [call for call in calls if call[:2] == ["issue", "create"]]
    assert len(created) == 1
    assert created[0][created[0].index("--title") + 1] == "Source alert: eodi"


WORKFLOWS = pathlib.Path(__file__).parent.parent / ".github" / "workflows"
PREFIX = ["uv", "run", "tracker"]


def tracker_commands():
    found = []
    for path in sorted(WORKFLOWS.glob("*.y*ml")):
        for job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values():
            for step in job.get("steps", []):
                script = step.get("run", "").replace("\\\n", " ")
                for line in script.splitlines():
                    words = shlex.split(line)
                    if words[:3] == PREFIX:
                        found.append(pytest.param(words[3:], id=" ".join(words)))
    return found


def test_the_workflows_call_the_tracker_command():
    assert tracker_commands()


@pytest.mark.parametrize("arguments", tracker_commands())
def test_each_tracker_command_of_the_workflows_parses(arguments):
    cli.build_parser().parse_args(arguments)
