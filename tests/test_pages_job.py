"""The Pages workflow and its two callers, which cannot run on a pull request, so a read of the files checks them, and the pins of the actions of every workflow."""

import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / ".github" / "workflows"


def load(name):
    return yaml.safe_load((FOLDER / name).read_text(encoding="utf-8"))


PAGES_FILE = load("pages.yml")
PAGES = PAGES_FILE["jobs"]["pages"]
DATA = load("data.yml")["jobs"]
DEPLOY = load("deploy.yml")["jobs"]
CHECK = next(
    s for s in PAGES["steps"] if s.get("name") == "Check that both pages answer"
)
CALLER_PERMISSIONS = {
    "contents": "read",
    "actions": "read",
    "pages": "write",
    "id-token": "write",
}


def test_the_pages_workflow_starts_on_a_call_and_by_hand_only():
    # PyYAML reads the key `on` as True.
    assert set(PAGES_FILE[True]) == {"workflow_call", "workflow_dispatch"}


def test_the_pages_job_runs_on_main_only_in_one_queued_group_with_the_pages_environment():
    assert PAGES["if"] == "${{ !cancelled() && github.ref == 'refs/heads/main' }}"
    assert PAGES["environment"]["name"] == "github-pages"
    assert PAGES["concurrency"] == {
        "group": "pages",
        "cancel-in-progress": False,
        "queue": "max",
    }


def test_the_pages_job_checks_out_main_and_builds_without_streamlit_and_reads_only_the_badge_artifact():
    steps = PAGES["steps"]
    commands = [step.get("run", "") for step in steps]
    [checkout] = [s for s in steps if s.get("uses", "").startswith("actions/checkout@")]
    assert checkout["with"]["ref"] == "main"
    assert "uv sync --locked --no-install-package streamlit" in commands
    assert "uv run --no-sync tracker site --out site" in commands
    [download] = [s for s in steps if "download-artifact" in s.get("uses", "")]
    assert download["with"]["name"] == "coverage-badge"


def test_the_pages_job_compiles_the_catalogues_before_it_builds_the_site():
    commands = [step.get("run", "") for step in PAGES["steps"]]
    compile_step = "uv run --no-sync pybabel compile -d src/tracker/locales"
    build_step = "uv run --no-sync tracker site --out site"
    assert commands.index(compile_step) < commands.index(build_step)


def test_the_merge_run_calls_pages_after_the_checks_only_and_next_to_the_image():
    call = DEPLOY["pages"]
    assert call["uses"] == "./.github/workflows/pages.yml"
    assert call["needs"] == "checks"
    assert call["permissions"] == CALLER_PERMISSIONS
    assert DEPLOY["image"]["needs"] == "checks"
    assert "concurrency" not in call
    assert "if" not in call


def test_the_data_run_calls_pages_after_the_publish_and_the_failure_jobs_wait_for_it():
    call = DATA["pages"]
    assert call["uses"] == "./.github/workflows/pages.yml"
    assert call["needs"] == "publish"
    assert "if" not in call
    assert call["permissions"] == CALLER_PERMISSIONS
    assert "concurrency" not in call
    assert "pages" in DATA["report-failure"]["needs"]
    assert "pages" in DATA["close-failure"]["needs"]


COVERAGE = PAGES_FILE["jobs"]["coverage"]
CI_TESTS = load("ci.yml")["jobs"]["tests"]


def coverage_step(name):
    return next(s for s in COVERAGE["steps"] if s.get("name") == name)


def test_only_the_coverage_job_may_read_the_runs_and_the_pages_job_keeps_its_scopes():
    assert COVERAGE["permissions"] == {"contents": "read", "actions": "read"}
    assert COVERAGE["if"] == "github.ref == 'refs/heads/main'"
    assert PAGES["permissions"] == {
        "contents": "read",
        "pages": "write",
        "id-token": "write",
    }
    assert PAGES["needs"] == "coverage"


def test_a_failed_lookup_or_download_of_the_figure_does_not_fail_the_job():
    lookup = coverage_step("Find the last successful test run on main")
    download = coverage_step("Get its coverage figure")
    assert lookup["continue-on-error"] is True
    assert download["continue-on-error"] is True
    assert download["if"] == "steps.run.outputs.id != ''"
    assert download["with"]["github-token"] == "${{ github.token }}"
    assert download["with"]["run-id"] == "${{ steps.run.outputs.id }}"
    badge = coverage_step("Write the badge file")
    assert "if" not in badge
    assert "continue-on-error" not in badge
    assert COVERAGE["steps"].index(badge) > COVERAGE["steps"].index(download)


def test_the_site_job_takes_the_badge_file_but_a_missing_one_does_not_fail_it():
    step = next(
        s for s in PAGES["steps"] if s.get("name") == "Add the coverage badge file"
    )
    assert step["continue-on-error"] is True
    assert step["with"]["path"] == "site/badges"
    names = [s.get("name") for s in PAGES["steps"]]
    assert names.index("Build the site") < names.index(step["name"])
    assert names.index(step["name"]) < names.index("Keep the site for the deploy")


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("4242\n", "id=4242\n"), ("", "id=\n")],
    ids=["a-run", "no-run"],
)
def test_the_lookup_asks_for_a_push_run_on_main_that_succeeded_and_gives_its_id(
    tmp_path, answer, expected
):
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "gh").write_text(
        f'#!/bin/sh\necho "$@" > "{tmp_path}/args"\nprintf %s "{answer.strip()}"\n'
    )
    (fake / "gh").chmod(0o755)
    output = tmp_path / "output"
    env = {"PATH": f"{fake}:/usr/bin:/bin", "GITHUB_OUTPUT": str(output)}
    step = coverage_step("Find the last successful test run on main")

    subprocess.run(["bash", "-e", "-c", step["run"]], check=True, env=env)

    args = (tmp_path / "args").read_text().split()
    for flag, value in [
        ("--workflow", "ci.yml"),
        ("--branch", "main"),
        ("--event", "push"),
        ("--status", "success"),
    ]:
        assert args[args.index(flag) + 1] == value
    assert output.read_text() == expected


def test_the_test_run_keeps_the_coverage_figure_after_the_tests_pass():
    steps = CI_TESTS["steps"]
    run = next(s for s in steps if s.get("name") == "Run the tests")
    keep = next(s for s in steps if s.get("name") == "Keep the coverage figure")
    assert "--cov-report=json:coverage.json" in run["run"]
    assert steps.index(keep) == steps.index(run) + 1
    assert "if" not in keep
    assert keep["with"] == {
        "name": "coverage",
        "path": "coverage.json",
        "if-no-files-found": "error",
    }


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
