"""One alert issue per source, kept open while the source has a cause.

`tracker quality` writes `alerts.json`: each source with a cause, or with a
failed download of a live source, maps to `{"causes": [{"cause": text, "at": time
or null}], "download_error": text or null}`. A failed download of a live source is
no cause by itself: only a cause opens an issue or keeps it open, and the
download error goes in the comment apart from the causes. The cause
`refresh failed: <error>` is, for a live source, a refresh that failed after a
successful download, and, for a static source, any failed refresh. `plan` compares the
file with the open alert issues, and `sync` runs the plan with the `gh` command.
A source gets one open issue, titled with its name. A run in which a cause
remains comments on that issue. The issue closes on the first run in which the
source has no cause at all. When several open issues hold the title of one
source, the one with the lowest number is the one kept, and each other closes
with a comment that names it.
"""

import json
import logging
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from tracker.errors import UserError
from tracker.sources import DOCS_URL, SOURCE_ALERT_LABEL

logger = logging.getLogger(__name__)

TITLE_PREFIX = "Source alert: "
HELP = (
    f"See [what to do about each cause]({DOCS_URL}operations.html#source-alert) "
    "on the Operations page."
)

Gh = Callable[[Sequence[str]], str]


@dataclass(frozen=True)
class Action:
    """One step on the alert issues of a source.

    The step is `open` a new issue, `comment` on an open one, `close` one, or
    `close-duplicate` for an open issue of a source that has a
    lower-numbered open issue. It carries the causes in this run (empty
    for `close` and `close-duplicate`), the number of the open issue (None for
    `open`), the error of a failed download of a live source in this run, which
    is no cause, and the number of the kept issue (only for `close-duplicate`).
    """

    kind: Literal["open", "comment", "close", "close-duplicate"]
    source: str
    causes: tuple[str, ...]
    number: int | None = None
    download_error: str | None = None
    kept: int | None = None


def title(source: str) -> str:
    """The title of the alert issue of a source."""
    return f"{TITLE_PREFIX}{source}"


def plan(
    alerts: Mapping[str, Mapping[str, Any]], open_issues: Sequence[Mapping[str, Any]]
) -> list[Action]:
    """Decide what to do with the alert issues.

    Args:
        alerts: The `alerts.json` of `tracker quality`: each source mapped to its
            causes and its failed download. Only the causes count.
        open_issues: The open issues with the alert label, each with `number` and
            `title`.

    Returns:
        The actions: open an issue for a source with a cause and no open issue,
        comment on the open issue of a source that still has a cause, and close
        the open issue of a source with no cause. A failed download is no cause:
        it opens nothing and keeps nothing open, and each action of its source
        carries it. When a source has several open issues, the lowest number is
        the kept one and gets the action above; each other one closes as a
        duplicate that names the kept one, with or without a cause. An open
        issue whose title is not an alert title is left alone.
    """
    issues: dict[str, list[int]] = {}
    for issue in open_issues:
        if issue["title"].startswith(TITLE_PREFIX):
            source = issue["title"].removeprefix(TITLE_PREFIX)
            issues.setdefault(source, []).append(issue["number"])
    numbers = {source: min(found) for source, found in issues.items()}
    actions: list[Action] = []
    causes = {
        source: tuple(
            cause["cause"]
            if cause["at"] is None
            else f"{cause['cause']} (from the run of {cause['at']})"
            for cause in entry["causes"]
        )
        for source, entry in alerts.items()
    }
    downloads = {source: entry["download_error"] for source, entry in alerts.items()}
    for source, found in sorted(causes.items()):
        if found:
            number = numbers.get(source)
            kind: Literal["open", "comment"] = "open" if number is None else "comment"
            actions.append(Action(kind, source, found, number, downloads[source]))
    actions += [
        Action("close", source, (), number, downloads.get(source))
        for source, number in sorted(numbers.items())
        if not causes.get(source)
    ]
    actions += [
        Action("close-duplicate", source, (), number, kept=kept)
        for source, found in sorted(issues.items())
        for kept in [numbers[source]]
        for number in sorted(found)
        if number != kept
    ]
    return actions


def body(action: Action, run_url: str) -> str:
    """The text of the issue, of the comment or of the closing comment.

    The causes come first. A failed download follows in a part of its own, since
    it keeps no issue open. A text with causes then links their fixes: the comment
    too, because an issue can be older than the link. The closing text of a new issue
    stays last.
    """
    download = ""
    if action.download_error is not None:
        download = (
            "\n\nFailed download (not a cause by itself, it keeps no issue open):"
            f"\n\n- {action.download_error}"
        )
    if action.kind == "close-duplicate":
        return (
            f"This issue duplicates #{action.kept}, the open alert issue of this "
            f"source with the lowest number. The alert goes on there. Closed in "
            f"the run {run_url}."
        )
    if action.kind == "close":
        return f"No cause remains for this source in the run {run_url}.{download}"
    causes = "\n".join(f"- {cause}" for cause in action.causes)
    if action.kind == "comment":
        return (
            f"The run {run_url} still finds a cause for this source:\n\n"
            f"{causes}{download}\n\n{HELP}"
        )
    return (
        f"The source `{action.source}` has a cause in the run {run_url}:\n\n"
        f"{causes}{download}\n\n{HELP} This issue closes on the first run in which "
        "the source has no cause."
    )


def sync(alerts_path: Path, run_url: str, gh: Gh) -> list[Action]:
    """Open, comment on or close the alert issues for one run.

    Args:
        alerts_path: The `alerts.json` of `tracker quality`.
        run_url: Link of the run, written in each issue and comment.
        gh: Runs `gh` with the given arguments and returns its output.

    Returns:
        The actions that were done.

    Raises:
        UserError: The alerts file does not exist.
    """
    try:
        text = alerts_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise UserError(
            f"no alerts file at {alerts_path}, run `tracker quality`"
        ) from None
    alerts = json.loads(text)
    gh(
        ["label", "create", SOURCE_ALERT_LABEL, "--force", "--color", "D93F0B"]
        + ["--description", "A source has a cause that needs a look"]
    )
    listed = gh(
        [
            "issue",
            "list",
            "--label",
            SOURCE_ALERT_LABEL,
            "--state",
            "open",
            "--limit",
            "200",
        ]
        + ["--json", "number,title"]
    )
    actions = plan(alerts, json.loads(listed))
    for action in actions:
        text = body(action, run_url)
        if action.kind == "open":
            gh(
                [
                    "issue",
                    "create",
                    "--label",
                    SOURCE_ALERT_LABEL,
                    "--title",
                    title(action.source),
                ]
                + ["--body", text]
            )
        elif action.kind == "comment":
            gh(["issue", "comment", str(action.number), "--body", text])
        else:
            gh(["issue", "close", str(action.number), "--comment", text])
        logger.info("%s the alert issue of %s", action.kind, action.source)
    return actions


def run_gh(arguments: Sequence[str]) -> str:
    """Run `gh` and return its output.

    Args:
        arguments: The arguments of `gh`.

    Returns:
        The standard output of `gh`.

    Raises:
        UserError: `gh` exited with a code that is not 0. The message names
            the subcommand and holds the `stderr` of `gh`, or its exit code
            when `stderr` is empty. It never holds the arguments, which can
            hold the text of an alert.
    """
    done = subprocess.run(
        ["gh", *arguments], check=False, capture_output=True, text=True
    )
    if done.returncode != 0:
        subcommand = " ".join(["gh", *arguments[:2]])
        reason = done.stderr.strip() or f"exit code {done.returncode}"
        raise UserError(f"{subcommand} failed: {reason}")
    return done.stdout
