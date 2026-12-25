"""The Pages job of data.yml, which cannot run on a pull request, so a read of the file checks it, and the pins of the actions of every workflow."""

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
    assert PAGES["needs"] == "publish"
    assert "uv sync --locked --no-install-package streamlit" in commands
    assert "uv run --no-sync tracker site --out site" in commands


def test_the_pages_job_compiles_the_catalogues_before_it_builds_the_site():
    commands = [step.get("run", "") for step in PAGES["steps"]]
    compile_step = "uv run --no-sync pybabel compile -d src/tracker/locales"
    build_step = "uv run --no-sync tracker site --out site"
    assert commands.index(compile_step) < commands.index(build_step)


WORKFLOWS = sorted(
    p
    for pattern in ("*.yml", "*.yaml")
    for p in (ROOT / ".github" / "workflows").glob(pattern)
)


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_every_action_of_every_workflow_is_pinned_to_a_full_commit(path):
    jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
    used = [
        step["uses"]
        for job in jobs.values()
        for step in job.get("steps", [])
        if "uses" in step
    ]
    used += [job["uses"] for job in jobs.values() if "uses" in job]
    remote = [u for u in used if not u.startswith("./")]
    assert [u for u in remote if not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u)] == []


@pytest.mark.parametrize(
    ("en_codes", "fr_codes", "exit_code", "requested", "waits"),
    [
        ("200", "200", 0, ["en", "fr"], 0),
        ("200", "404", 1, ["en"] + ["fr"] * 5, 4),
        ("200", "404 404 200", 0, ["en", "fr", "fr", "fr"], 2),
        ("404", "200", 1, ["en"] * 5 + ["fr"], 4),
    ],
    ids=["both-answer", "fr-never-answers", "fr-recovers", "en-never-answers"],
)
def test_the_check_step_fails_unless_en_and_fr_answer_200_within_five_tries(
    tmp_path, en_codes, fr_codes, exit_code, requested, waits
):
    fake = tmp_path / "bin"
    fake.mkdir()
    log = tmp_path / "requests"
    (fake / "curl").write_text(
        """#!/bin/sh
for a; do u=$a; done
echo "$u" >> "$LOG"
case "$u" in */fr/) lang=fr; codes=$FR_CODES;; *) lang=en; codes=$EN_CODES;; esac
n=$(grep -c "/$lang/" "$LOG")
code=200
i=0
for c in $codes; do i=$((i + 1)); code=$c; [ "$i" -ge "$n" ] && break; done
printf %s "$code"
"""
    )
    (fake / "sleep").write_text('#!/bin/sh\necho >> "$LOG.sleeps"\n')
    for tool in fake.iterdir():
        tool.chmod(0o755)
    env = {
        "PATH": f"{fake}:/usr/bin:/bin",
        "LOG": str(log),
        "EN_CODES": en_codes,
        "FR_CODES": fr_codes,
        "PAGE_URL": "https://site.example/base/",
    }

    done = subprocess.run(
        ["bash", "-e", "-c", CHECK["run"]], check=False, env=env, capture_output=True
    )

    assert done.returncode == exit_code
    assert log.read_text().split() == [
        f"https://site.example/base/{language}/" for language in requested
    ]
    sleeps = tmp_path / "requests.sleeps"
    assert (len(sleeps.read_text().splitlines()) if sleeps.exists() else 0) == waits
