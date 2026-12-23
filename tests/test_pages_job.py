"""The Pages job of data.yml: it cannot run on a pull request, so a read of the file checks it."""

import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
JOBS = yaml.safe_load(
    (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
)["jobs"]
PAGES = JOBS["pages"]
CHECK = next(
    s for s in PAGES["steps"] if s.get("name") == "Check that both pages answer"
)


def test_the_pages_job_runs_on_main_only_and_builds_without_streamlit():
    commands = [step.get("run", "") for step in PAGES["steps"]]
    assert PAGES["if"] == "github.ref == 'refs/heads/main'"
    assert "uv sync --locked --no-install-package streamlit" in commands
    assert "uv run --no-sync tracker site --build build --out site" in commands


@pytest.mark.parametrize("job", sorted(JOBS))
def test_every_action_of_data_yml_is_pinned_to_a_full_commit(job):
    used = [s["uses"] for s in JOBS[job]["steps"] if "uses" in s]
    assert [u for u in used if not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u)] == []


@pytest.mark.parametrize(
    ("fr_code", "exit_code", "requested"),
    [("200", 0, ["en", "fr"]), ("404", 1, ["en"] + ["fr"] * 5)],
    ids=["both-answer", "fr-never-answers"],
)
def test_the_check_step_fails_unless_en_and_fr_answer_200(
    tmp_path, fr_code, exit_code, requested
):
    fake = tmp_path / "bin"
    fake.mkdir()
    log = tmp_path / "requests"
    (fake / "curl").write_text(
        '#!/bin/sh\nfor a; do u=$a; done\necho "$u" >> "$LOG"\n'
        f'case "$u" in */fr/) printf {fr_code};; *) printf 200;; esac\n'
    )
    (fake / "sleep").write_text("#!/bin/sh\n")
    for tool in fake.iterdir():
        tool.chmod(0o755)
    env = {
        "PATH": f"{fake}:/usr/bin:/bin",
        "LOG": str(log),
        "PAGE_URL": "https://site.example/base/",
    }

    done = subprocess.run(
        ["bash", "-c", CHECK["run"]], check=False, env=env, capture_output=True
    )

    assert done.returncode == exit_code
    assert log.read_text().split() == [
        f"https://site.example/base/{language}/" for language in requested
    ]
