"""The alert issues: one per source, open while a cause remains."""

import json
import subprocess

import pandas as pd
import pytest
import yaml
from conftest import ROOT

from tracker import alerts, quality
from tracker.errors import UserError

NOW = pd.Timestamp("2026-11-27T04:17:00Z")
RUN = "https://example.org/run/1"
FRESH = NOW - pd.Timedelta(hours=2)
STALE = NOW - pd.Timedelta(days=4)
ROWS = pd.DataFrame({"id": [1]})


class FakeGh:
    """An in-memory issue tracker that answers the `gh` calls of `sync`."""

    def __init__(self):
        self.issues = {}
        self.comments = {}

    def __call__(self, arguments):
        arguments = list(arguments)
        kind = arguments[:2]
        if kind == ["issue", "list"]:
            listed = [
                {"number": number, "title": issue["title"]}
                for number, issue in self.issues.items()
                if issue["open"]
            ]
            return json.dumps(listed)
        if kind == ["issue", "create"]:
            number = len(self.issues) + 1
            title = arguments[arguments.index("--title") + 1]
            self.issues[number] = {"title": title, "open": True}
            self.comments[number] = []
        elif kind[0] == "issue":
            number = int(arguments[2])
            flag = "--body" if kind[1] == "comment" else "--comment"
            self.comments[number].append(arguments[arguments.index(flag) + 1])
            if kind[1] == "close":
                self.issues[number]["open"] = False
        return ""

    def open_titles(self):
        return [i["title"] for i in self.issues.values() if i["open"]]


def run_once(tmp_path, gh, found):
    path = tmp_path / "alerts.json"
    path.write_text(json.dumps(found), encoding="utf-8")
    return [action.kind for action in alerts.sync(path, RUN, gh)]


BOOM = {
    "error": "boom",
    "download": False,
    "refresh_error": "boom",
    "refresh_failed_at": NOW.isoformat(),
}


def eodi_causes(fetched, failure=None):
    found = quality.causes("eodi", ROWS, fetched, failure, NOW)
    return {"eodi": quality.alert_entry("eodi", found, failure)} if found else {}


def test_full_cycle_of_one_cause(tmp_path):
    gh = FakeGh()
    stale = eodi_causes(STALE)
    assert "no successful fetch" in stale["eodi"]["causes"][0]["cause"]
    assert run_once(tmp_path, gh, stale) == ["open"]
    assert gh.open_titles() == ["Source alert: eodi"]
    assert run_once(tmp_path, gh, stale) == ["comment"]
    assert len(gh.issues) == 1
    assert len(gh.comments[1]) == 1
    assert run_once(tmp_path, gh, eodi_causes(FRESH)) == ["close"]
    assert gh.open_titles() == []


def test_two_causes_keep_the_alert_open_until_the_last_ends(tmp_path):
    gh = FakeGh()
    both = eodi_causes(STALE, BOOM)
    assert len(both["eodi"]["causes"]) == 2
    assert run_once(tmp_path, gh, both) == ["open"]
    only_failure = eodi_causes(FRESH, BOOM)
    assert len(only_failure["eodi"]["causes"]) == 1
    assert run_once(tmp_path, gh, only_failure) == ["comment"]
    assert "refresh failed: boom" in gh.comments[1][-1]
    assert gh.open_titles() == ["Source alert: eodi"]
    assert run_once(tmp_path, gh, eodi_causes(FRESH)) == ["close"]
    assert gh.open_titles() == []


HEADING = "Failed download (not a cause by itself, it keeps no issue open):"
CLOSING = (
    "See the runbook in the maintainer guide. This issue closes on the first "
    "run in which the source has no cause."
)
NO_ROW = {"cause": "no row in the clean table", "at": None}


def entry(causes=(), download_error=None):
    return {"causes": list(causes), "download_error": download_error}


def test_a_failed_download_goes_in_a_part_apart_and_keeps_an_open_issue_open(tmp_path):
    gh = FakeGh()
    run_once(tmp_path, gh, {"eodi": entry([NO_ROW])})

    kinds = run_once(tmp_path, gh, {"eodi": entry([NO_ROW], "RuntimeError: HTTP 500")})

    assert kinds == ["comment"]
    assert gh.open_titles() == ["Source alert: eodi"]
    assert gh.comments[1][-1] == (
        f"The run {RUN} still finds a cause for this source:\n\n"
        f"- no row in the clean table\n\n{HEADING}\n\n- RuntimeError: HTTP 500"
    )


def test_the_closing_comment_shows_a_download_that_still_fails(tmp_path):
    gh = FakeGh()
    run_once(tmp_path, gh, {"eodi": entry([NO_ROW])})

    kinds = run_once(tmp_path, gh, {"eodi": entry([], "RuntimeError: HTTP 500")})

    assert kinds == ["close"]
    assert gh.open_titles() == []
    assert gh.comments[1][-1] == (
        f"No cause remains for this source in the run {RUN}.\n\n{HEADING}\n\n"
        "- RuntimeError: HTTP 500"
    )


def test_a_failed_download_of_less_than_three_days_opens_no_issue(tmp_path):
    gh = FakeGh()

    kinds = run_once(tmp_path, gh, {"eodi": entry([], "RuntimeError: HTTP 500")})

    assert kinds == []
    assert gh.issues == {}


def test_a_new_issue_lists_the_download_after_the_causes_and_before_the_closing(
    tmp_path,
):
    gh = FakeGh()
    found = {"eodi": entry([NO_ROW], "RuntimeError: HTTP 500")}
    text = alerts.body(alerts.plan(found, [])[0], RUN)

    assert text == (
        f"The source `eodi` has a cause in the run {RUN}:\n\n"
        f"- no row in the clean table\n\n{HEADING}\n\n- RuntimeError: HTTP 500"
        f"\n\n{CLOSING}"
    )
    assert run_once(tmp_path, gh, found) == ["open"]


def test_a_cause_from_an_earlier_run_names_that_run_and_the_download_follows():
    at = "2026-11-26T04:17:00+00:00"
    mapping = {"cause": "refresh failed: ValueError: bad file", "at": at}
    stale = {
        "cause": "no successful fetch since 2026-11-26 (more than 3 days)",
        "at": None,
    }
    found = {"eodi": entry([mapping, stale], "OSError: HTTP 500")}
    issue = [{"number": 3, "title": "Source alert: eodi"}]

    (action,) = alerts.plan(found, issue)

    assert alerts.body(action, RUN) == (
        f"The run {RUN} still finds a cause for this source:\n\n"
        f"- refresh failed: ValueError: bad file (from the run of {at})\n"
        f"- no successful fetch since 2026-11-26 (more than 3 days)\n\n"
        f"{HEADING}\n\n- OSError: HTTP 500"
    )


def test_each_source_has_its_own_issue_and_closes_alone():
    open_issues = [
        {"number": 4, "title": "Source alert: eodi"},
        {"number": 5, "title": "Source alert: leiden"},
        {"number": 6, "title": "Another issue"},
    ]
    done = alerts.plan({"leiden": entry([NO_ROW])}, open_issues)
    assert [(a.kind, a.source, a.number) for a in done] == [
        ("comment", "leiden", 5),
        ("close", "eodi", 4),
    ]


@pytest.mark.parametrize(
    ("found", "kept_kind"),
    [([NO_ROW], "comment"), ([], "close")],
    ids=["cause", "none"],
)
def test_a_second_open_issue_of_a_source_closes_and_names_the_lowest_number(
    tmp_path, found, kept_kind
):
    gh = FakeGh()
    gh.issues = {
        7: {"title": "Source alert: eodi", "open": True},
        3: {"title": "Source alert: eodi", "open": True},
        5: {"title": "Another issue", "open": True},
        9: {"title": "Source alert: leiden", "open": True},
    }
    gh.comments = {number: [] for number in gh.issues}

    kinds = run_once(tmp_path, gh, {"eodi": entry(found), "leiden": entry([NO_ROW])})

    assert sorted(kinds) == sorted([kept_kind, "close-duplicate", "comment"])
    assert [i["open"] for n, i in sorted(gh.issues.items())] == [
        kept_kind == "comment",
        True,
        False,
        True,
    ]
    assert len(gh.comments[3]) == 1
    assert gh.comments[5] == []
    duplicate = gh.comments[7]
    assert len(duplicate) == 1
    assert "#3" in duplicate[0]
    assert "#7" not in duplicate[0]
    assert "No cause remains" not in duplicate[0]


@pytest.mark.parametrize(
    ("script", "message"),
    [
        ("echo out", None),
        ("echo 'HTTP 401: bad credentials' >&2; exit 1", "HTTP 401: bad credentials"),
        ("exit 3", "exit code 3"),
    ],
    ids=["success", "stderr", "empty-stderr"],
)
def test_run_gh_returns_the_output_or_raises_with_the_gh_message(
    tmp_path, monkeypatch, script, message
):
    gh = tmp_path / "gh"
    gh.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    arguments = ["issue", "create", "--body", "ALERT TEXT"]
    if message is None:
        assert alerts.run_gh(arguments) == "out\n"
        return
    with pytest.raises(UserError) as error:
        alerts.run_gh(arguments)
    assert str(error.value) == f"gh issue create failed: {message}"


def test_the_alert_job_can_write_issues_and_close_failure_leaves_alerts_open():
    workflow = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    assert workflow["source-alerts"]["permissions"]["issues"] == "write"
    closing = yaml.dump(workflow["close-failure"]["steps"])
    assert "pipeline-failure" in closing
    assert alerts.LABEL not in closing


def test_the_heartbeat_job_waits_for_the_source_alerts_job_and_not_for_history():
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    assert "source-alerts" in jobs["heartbeat"]["needs"]
    assert "history" not in jobs["heartbeat"]["needs"]


NOT_REPORTED = {"report-failure", "close-failure", "heartbeat"}


@pytest.mark.parametrize("name", ["report-failure", "close-failure"])
def test_the_alert_and_close_jobs_wait_for_every_job_that_they_must_see(name):
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    seen = set(jobs) - NOT_REPORTED
    assert seen - set(jobs[name]["needs"]) == set()


def reads_every_need(condition, needs):
    """Tells whether a condition reads the result of each job in needs."""
    return "needs.*.result" in condition or all(
        f"needs.{name}.result" in condition for name in needs
    )


@pytest.mark.parametrize("name", ["report-failure", "close-failure", "heartbeat"])
def test_a_job_stopped_by_its_time_limit_is_read_in_every_need(name):
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    condition = str(jobs[name]["if"])
    assert reads_every_need(condition, jobs[name]["needs"]), name
    assert "'cancelled'" in condition


def top_level_parts(condition, operator):
    """Splits a condition at an operator that is outside every parenthesis."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(condition):
        depth += (condition[i] == "(") - (condition[i] == ")")
        if depth == 0 and condition.startswith(operator, i):
            parts.append(condition[start:i].strip())
            start = i = i + len(operator)
        else:
            i += 1
    parts.append(condition[start:].strip())
    return parts


def test_report_failure_reads_a_stop_and_the_workflow_runs_by_dispatch_only():
    workflow = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )
    assert set(workflow[True]) == {"workflow_dispatch"}
    scheduled = workflow[True]["workflow_dispatch"]["inputs"]["scheduled"]
    assert scheduled["type"] == "boolean"
    assert scheduled["default"] is False
    condition = str(workflow["jobs"]["report-failure"]["if"])
    parts = top_level_parts(condition, "||")
    assert len(parts) == 2
    failed, stopped = sorted(parts, key=lambda part: "cancelled" in part)
    assert failed == "failure()"
    assert "!cancelled()" in stopped
    assert "'cancelled'" in stopped


@pytest.mark.parametrize("name", ["close-failure", "heartbeat"])
def test_close_failure_and_heartbeat_skip_after_a_stop(name):
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    parts = top_level_parts(str(jobs[name]["if"]), "&&")
    assert "!contains(needs.*.result, 'cancelled')" in parts


@pytest.mark.parametrize("name", ["close-failure", "heartbeat"])
def test_close_failure_and_heartbeat_run_when_a_needed_job_is_skipped(name):
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    condition = str(jobs[name]["if"]).removeprefix("${{").removesuffix("}}").strip()
    parts = top_level_parts(condition, "&&")
    assert "!failure()" in parts
    assert "!cancelled()" in parts


@pytest.mark.parametrize("name", ["close-failure", "heartbeat"])
def test_close_failure_and_heartbeat_run_on_a_daily_run_only(name):
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    condition = str(jobs[name]["if"]).removeprefix("${{").removesuffix("}}").strip()
    parts = top_level_parts(condition, "&&")
    assert "inputs.scheduled" in parts
    assert "schedule" not in condition.replace("inputs.scheduled", "")


@pytest.mark.parametrize(
    ("url", "pinged"), [("", False), ("https://monitor.example/ping", True)]
)
def test_the_heartbeat_step_pings_only_when_its_address_is_set(tmp_path, url, pinged):
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    script = jobs["heartbeat"]["steps"][0]["run"]
    calls = tmp_path / "calls"
    curl = tmp_path / "curl"
    curl.write_text(f'#!/bin/sh\necho "$@" >> "{calls}"\n', encoding="utf-8")
    curl.chmod(0o755)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", "HEARTBEAT_URL": url}
    subprocess.run(
        ["bash", "-e", "-c", script], check=True, env=env, capture_output=True
    )
    assert calls.exists() is pinged
    if pinged:
        assert url in calls.read_text(encoding="utf-8")


def test_the_alert_job_runs_on_main_only():
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "data.yml").read_text(encoding="utf-8")
    )["jobs"]
    assert jobs["source-alerts"]["if"] == "github.ref == 'refs/heads/main'"
    assert jobs["source-alerts"]["if"] == jobs["publish"]["if"]


def test_a_missing_alerts_file_is_a_user_error_that_names_the_file(tmp_path):
    missing = tmp_path / "alerts.json"
    with pytest.raises(UserError, match="alerts.json"):
        alerts.sync(missing, "https://run", lambda args: "[]")
