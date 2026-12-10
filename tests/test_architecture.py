"""The `--check` mode of scripts/architecture.py."""

import importlib.util

import pytest
from conftest import ROOT

spec = importlib.util.spec_from_file_location(
    "architecture", ROOT / "scripts" / "architecture.py"
)
architecture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(architecture)


def test_check_fails_with_the_command_to_run_when_the_page_is_stale(
    tmp_path, monkeypatch, capsys
):
    output = tmp_path / "docs" / "architecture.md"
    output.parent.mkdir()
    output.write_text("old\n", encoding="utf-8")
    monkeypatch.setattr(architecture, "ROOT", tmp_path)
    monkeypatch.setattr(architecture, "OUTPUT", output)
    monkeypatch.setattr(architecture, "render", lambda: "new\n")
    monkeypatch.setattr("sys.argv", ["architecture.py", "--check"])
    with pytest.raises(
        SystemExit,
        match="docs/architecture.md is out of date. "
        "Run: uv run python scripts/architecture.py",
    ):
        architecture.main()
    assert "-old" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        pytest.param(
            {"run": "uv run tracker ingest live", "env": {"KEY": "${{ secrets.KEY }}"}},
            "",
            id="ingest-with-secret-adds-no-node",
        ),
        pytest.param(
            {"run": "./probe.sh", "env": {"KEY": "${{ secrets.KEY }}"}},
            "Data",
            id="other-step-with-secret-gives-job-name",
        ),
    ],
)
def test_service_of_a_step_that_uses_a_secret_and_matches_no_pattern(step, expected):
    assert architecture.service(step, "Data") == expected
