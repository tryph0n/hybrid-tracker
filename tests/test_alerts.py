"""The alert issues: one per source, open while a cause remains."""

import json
import re
import subprocess

import pytest
import yaml
from conftest import ROOT
from workflow_helpers import workflow

from tracker.errors import UserError
from tracker.pipeline import alerts
from tracker.sources import SOURCE_ALERT_LABEL

RUN = "https://example.org/run/1"


class FakeGh:
    """An in-memory issue tracker that answers the `gh` calls of `sync`."""

    def __init__(self):
        self.issues = {}
        self.comments = {}
        self.labels = set()
        self.calls = []

    def __call__(self, arguments):
        arguments = list(arguments)
        self.calls.append(arguments[:2])
        kind = arguments[:2]
        if kind == ["label", "create"]:
            self.labels.add(arguments[2])
        elif kind == ["issue", "list"]:
            label = arguments[arguments.index("--label") + 1]
            listed = [
                {"number": number, "title": issue["title"]}
                for number, issue in self.issues.items()
                if issue["open"] and label in issue["labels"]
            ]
            return json.dumps(listed)
        elif kind == ["issue", "create"]:
            number = len(self.issues) + 1
            title = arguments[arguments.index("--title") + 1]
            label = arguments[arguments.index("--label") + 1]
            assert label in self.labels, f"unknown label {label}"
            self.issues[number] = {"title": title, "open": True, "labels": {label}}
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


STALE = {
    "cause": "no successful fetch since 2026-11-23 (more than 3 days)",
    "at": None,
}
BOOM = {"cause": "refresh failed: boom", "at": "2026-11-27T04:17:00+00:00"}


@pytest.mark.parametrize(
    ("runs", "remaining"),
    [
        (([STALE], [STALE], []), "no successful fetch since 2026-11-23"),
        (([STALE, BOOM], [BOOM], []), "refresh failed: boom"),
    ],
    ids=["one-cause", "two-causes"],
)
def test_the_alert_stays_open_while_a_cause_remains_and_closes_with_the_last(
    tmp_path, runs, remaining
):
    gh = FakeGh()
    gh.labels.add(SOURCE_ALERT_LABEL)

    steps = [
        (run_once(tmp_path, gh, {"eodi": entry(causes)}), gh.open_titles())
        for causes in runs
    ]

    assert steps == [
        (["open"], ["Source alert: eodi"]),
        (["comment"], ["Source alert: eodi"]),
        (["close"], []),
    ]
    assert len(gh.issues) == 1
    assert remaining in gh.comments[1][0]


HEADING = "Failed download (not a cause by itself, it keeps no issue open):"
OPERATIONS = "https://hybrid-tracker.readthedocs.io/en/latest/operations.html"
HELP = (
    f"See [what to do about each cause]({OPERATIONS}#source-alert) on the "
    "Operations page."
)
CLOSING = "This issue closes on the first run in which the source has no cause."
NO_ROW = {"cause": "no row in the clean table", "at": None}


def entry(causes=(), download_error=None):
    return {"causes": list(causes), "download_error": download_error}


TITLE = "Source alert: eodi"
DOWNLOAD = "RuntimeError: HTTP 500"
EARLIER_RUN = "2026-11-26T04:17:00+00:00"
MAPPING = {"cause": "refresh failed: ValueError: bad file", "at": EARLIER_RUN}
FETCH = {
    "cause": "no successful fetch since 2026-11-26 (more than 3 days)",
    "at": None,
}
OPEN_ISSUE = [{"number": 1, "title": TITLE}]


@pytest.mark.parametrize(
    ("issues", "found", "kind", "text"),
    [
        (
            OPEN_ISSUE,
            entry([NO_ROW], DOWNLOAD),
            "comment",
            (
                f"The run {RUN} still finds a cause for this source:\n\n"
                f"- no row in the clean table\n\n{HEADING}\n\n- {DOWNLOAD}"
                f"\n\n{HELP}"
            ),
        ),
        (
            OPEN_ISSUE,
            entry([], DOWNLOAD),
            "close",
            (
                f"No cause remains for this source in the run {RUN}.\n\n"
                f"{HEADING}\n\n- {DOWNLOAD}"
            ),
        ),
        (
            [],
            entry([NO_ROW], DOWNLOAD),
            "open",
            (
                f"The source `eodi` has a cause in the run {RUN}:\n\n"
                f"- no row in the clean table\n\n{HEADING}\n\n- {DOWNLOAD}"
                f"\n\n{HELP} {CLOSING}"
            ),
        ),
        (
            [{"number": 3, "title": TITLE}],
            entry([MAPPING, FETCH], DOWNLOAD),
            "comment",
            (
                f"The run {RUN} still finds a cause for this source:\n\n"
                f"- refresh failed: ValueError: bad file (from the run of "
                f"{EARLIER_RUN})\n"
                f"- no successful fetch since 2026-11-26 (more than 3 days)\n\n"
                f"{HEADING}\n\n- {DOWNLOAD}\n\n{HELP}"
            ),
        ),
    ],
    ids=["comment", "close", "open", "cause-from-an-earlier-run"],
)
def test_the_text_of_each_action_lists_the_causes_then_the_failed_download(
    issues, found, kind, text
):
    (action,) = alerts.plan({"eodi": found}, issues)

    assert (action.kind, alerts.body(action, RUN)) == (kind, text)


def test_a_download_error_with_no_cause_opens_no_issue(tmp_path):
    gh = FakeGh()
    gh.labels.add(SOURCE_ALERT_LABEL)

    kinds = run_once(tmp_path, gh, {"eodi": entry([], DOWNLOAD)})

    assert kinds == []
    assert gh.issues == {}


def test_the_first_sync_creates_the_label_before_the_issue_that_carries_it(tmp_path):
    gh = FakeGh()
    found = {"eodi": entry([NO_ROW])}

    assert run_once(tmp_path, gh, found) == ["open"]
    assert gh.calls.index(["label", "create"]) < gh.calls.index(["issue", "create"])
    assert gh.issues[1]["labels"] == {SOURCE_ALERT_LABEL}

    assert run_once(tmp_path, gh, found) == ["comment"]
    assert len(gh.issues) == 1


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
        7: {
            "title": "Source alert: eodi",
            "open": True,
            "labels": {SOURCE_ALERT_LABEL},
        },
        3: {
            "title": "Source alert: eodi",
            "open": True,
            "labels": {SOURCE_ALERT_LABEL},
        },
        5: {"title": "Another issue", "open": True, "labels": {SOURCE_ALERT_LABEL}},
        9: {
            "title": "Source alert: leiden",
            "open": True,
            "labels": {SOURCE_ALERT_LABEL},
        },
    }
    gh.labels.add(SOURCE_ALERT_LABEL)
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


def fake_gh_on_path(tmp_path, monkeypatch, script):
    gh = tmp_path / "gh"
    gh.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")


def test_run_gh_returns_the_output_of_gh(tmp_path, monkeypatch):
    fake_gh_on_path(tmp_path, monkeypatch, "echo out")

    assert alerts.run_gh(["issue", "create", "--body", "ALERT TEXT"]) == "out\n"


@pytest.mark.parametrize(
    ("script", "message"),
    [
        ("echo 'HTTP 401: bad credentials' >&2; exit 1", "HTTP 401: bad credentials"),
        ("exit 3", "exit code 3"),
    ],
    ids=["stderr", "empty-stderr"],
)
def test_run_gh_raises_with_the_gh_message(tmp_path, monkeypatch, script, message):
    fake_gh_on_path(tmp_path, monkeypatch, script)

    with pytest.raises(UserError) as error:
        alerts.run_gh(["issue", "create", "--body", "ALERT TEXT"])

    assert str(error.value) == f"gh issue create failed: {message}"


def test_the_failure_issue_links_the_run_and_the_fixes_of_a_failed_job(
    tmp_path, monkeypatch
):
    calls = tmp_path / "calls"
    fake_gh_on_path(tmp_path, monkeypatch, f'echo "$@" >> "{calls}"')
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("RUN_URL", RUN)
    script = workflow("data.yml")["jobs"]["report-failure"]["steps"][0]["run"]

    subprocess.run(["bash", "-e", "-c", script], check=True)

    created = calls.read_text(encoding="utf-8").splitlines()[-1]
    assert created.startswith("issue create")
    assert f"{RUN}. " in created
    assert f"({OPERATIONS}#data-run)" in created


def test_the_sections_that_the_alert_texts_link_exist():
    page = (ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    headings = re.findall(r"^#+ (.+)$", page, re.MULTILINE)
    assert {"Data run", "Source alert"} <= set(headings)


def test_the_alert_job_can_write_issues_and_close_failure_leaves_alerts_open():
    jobs = workflow("data.yml")["jobs"]
    assert jobs["source-alerts"]["permissions"]["issues"] == "write"
    closing = yaml.dump(jobs["close-failure"]["steps"])
    assert "pipeline-failure" in closing
    assert SOURCE_ALERT_LABEL not in closing


def test_the_heartbeat_waits_only_for_data_publish_and_source_alerts():
    jobs = workflow("data.yml")["jobs"]
    assert set(jobs["heartbeat"]["needs"]) == {"data", "publish", "source-alerts"}


NOT_REPORTED = {"report-failure", "close-failure", "heartbeat"}


@pytest.mark.parametrize("name", ["report-failure", "close-failure"])
def test_the_alert_and_close_jobs_wait_for_every_job_that_they_must_see(name):
    jobs = workflow("data.yml")["jobs"]
    seen = set(jobs) - NOT_REPORTED
    assert seen - set(jobs[name]["needs"]) == set()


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


def test_the_workflow_runs_by_dispatch_only_with_a_scheduled_input_off_by_default():
    triggers = workflow("data.yml")[True]
    assert set(triggers) == {"workflow_dispatch"}
    scheduled = triggers["workflow_dispatch"]["inputs"]["scheduled"]
    assert scheduled["type"] == "boolean"
    assert scheduled["default"] is False


def test_report_failure_runs_on_a_failure_or_on_a_stop_of_any_job():
    jobs = workflow("data.yml")["jobs"]
    condition = str(jobs["report-failure"]["if"])
    parts = top_level_parts(condition, "||")
    assert len(parts) == 2
    failed, stopped = sorted(parts, key=lambda part: "cancelled" in part)
    assert failed == "failure()"
    assert "!cancelled()" in stopped
    assert "'cancelled'" in stopped
    assert "needs.*.result" in stopped


@pytest.mark.parametrize("name", ["close-failure", "heartbeat"])
def test_close_failure_and_heartbeat_skip_after_a_stop(name):
    jobs = workflow("data.yml")["jobs"]
    parts = top_level_parts(str(jobs[name]["if"]), "&&")
    assert "!contains(needs.*.result, 'cancelled')" in parts


@pytest.mark.parametrize("name", ["close-failure", "heartbeat"])
def test_close_failure_and_heartbeat_run_when_a_needed_job_is_skipped(name):
    jobs = workflow("data.yml")["jobs"]
    condition = str(jobs[name]["if"]).removeprefix("${{").removesuffix("}}").strip()
    parts = top_level_parts(condition, "&&")
    assert "!failure()" in parts
    assert "!cancelled()" in parts


@pytest.mark.parametrize("name", ["close-failure", "heartbeat"])
def test_close_failure_and_heartbeat_run_on_a_daily_run_only(name):
    jobs = workflow("data.yml")["jobs"]
    condition = str(jobs[name]["if"]).removeprefix("${{").removesuffix("}}").strip()
    parts = top_level_parts(condition, "&&")
    assert "inputs.scheduled" in parts
    assert "schedule" not in condition.replace("inputs.scheduled", "")


@pytest.mark.parametrize(
    ("url", "addresses"),
    [("", []), ("https://monitor.example/ping", ["https://monitor.example/ping"])],
    ids=["no-address", "address"],
)
def test_the_heartbeat_step_pings_only_when_its_address_is_set(
    tmp_path, url, addresses
):
    jobs = workflow("data.yml")["jobs"]
    script = jobs["heartbeat"]["steps"][0]["run"]
    calls = tmp_path / "calls"
    curl = tmp_path / "curl"
    curl.write_text(
        f'#!/bin/sh\nfor last; do :; done\necho "$last" >> "{calls}"\n',
        encoding="utf-8",
    )
    curl.chmod(0o755)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", "HEARTBEAT_URL": url}
    subprocess.run(
        ["bash", "-e", "-c", script], check=True, env=env, capture_output=True
    )
    pinged = calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []
    assert pinged == addresses


def test_the_alert_job_runs_on_main_only():
    jobs = workflow("data.yml")["jobs"]
    assert jobs["source-alerts"]["if"] == "github.ref == 'refs/heads/main'"
    assert jobs["source-alerts"]["if"] == jobs["publish"]["if"]


def test_a_missing_alerts_file_is_a_user_error_that_names_the_file(tmp_path):
    missing = tmp_path / "alerts.json"
    with pytest.raises(UserError, match="alerts.json"):
        alerts.sync(missing, "https://run", lambda args: "[]")
