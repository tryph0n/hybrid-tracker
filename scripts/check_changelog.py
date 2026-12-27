"""Check that the changelog names each data version and links each entry to its commit.

Run from the repository root, with the full git history:

    uv run python scripts/check_changelog.py

It fails when:

- a value that `SCHEMA_VERSION` takes after the tag `v0.1.0` has no data entry in
  the git-cliff draft of the history after that tag;
- a value that `SCHEMA_VERSION` takes in a commit up to the last commit that changed
  `version` in `pyproject.toml` has no data entry in `CHANGELOG.md`;
- an entry of a release section newer than 0.1.0 does not end with a commit link;
- a `Data-Version` trailer of a commit after `v0.1.0` (read after the
  `commit_preprocessors` lines of `cliff.toml`) is not alone in the last paragraph
  of its message, does not have the form `Data-Version: X.Y.Z <change>`, or is on a
  commit that does not set `SCHEMA_VERSION` to that version.

On a pull request, the base is `git merge-base origin/$GITHUB_BASE_REF HEAD`, or the
revision given as the argument. The trailers of the commits after the base pass when
a commit of the branch sets their version, because the squash merge makes one commit.
The fix for a commit of `main` is a `commit_preprocessors` line in `cliff.toml`.
Each message names its fix.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from tracker.paths import ROOT

BASE_TAG = "v0.1.0"
BASE_VERSION = (0, 1, 0)
DRAFT_TAG = "v0.0.0"
SCHEMA = "src/tracker/schema.py"

DATA_ENTRY = re.compile(r"\*\*\[Data (\d+\.\d+\.\d+)\]")
SCHEMA_VERSION = re.compile(r'^SCHEMA_VERSION = "([^"]+)"', re.MULTILINE)
RELEASE_HEADING = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)\]")
TRAILER_START = re.compile(r"^Data-Version:")
TRAILER_FORM = re.compile(r"^Data-Version: (\d+\.\d+\.\d+) \S")
FOOTER_LINE = re.compile(r"^([\w-]+|BREAKING CHANGE)(: | #)")
TRAILER_FORM_HELP = "expected `Data-Version: X.Y.Z <change>`"
MAIN_COMMIT_FIX = (
    "If the commit is on main, correct its message with a `commit_preprocessors` "
    "line in cliff.toml."
)
COMMIT_URL = "https://github.com/tryph0n/hybrid-tracker/commit/"
COMMIT_LINK = re.compile(
    rf"\(\[`([0-9a-f]{{7}})`\]\({re.escape(COMMIT_URL)}([0-9a-f]{{40}})\)\)$"
)


def schema_version(source: str) -> str | None:
    """The value of `SCHEMA_VERSION` in the text of schema.py, or None."""
    match = SCHEMA_VERSION.search(source)
    return match.group(1) if match else None


def data_versions(text: str) -> set[str]:
    """The data versions that a changelog text names in a data entry."""
    return set(DATA_ENTRY.findall(text))


def missing_data_versions(required: set[str], text: str) -> list[str]:
    """The required data versions that the text has no data entry for, sorted."""
    return sorted(required - data_versions(text), key=version_key)


def version_key(version: str) -> tuple[int, ...]:
    """The version as a tuple of integers, which sorts in version order."""
    return tuple(int(part) for part in version.split("."))


def release_entries(changelog: str) -> list[str]:
    """The entries of each release section newer than 0.1.0, wrapped lines joined."""
    entries: list[str] = []
    in_new_release = False
    item: list[str] = []
    for line in changelog.splitlines() + [""]:
        heading = RELEASE_HEADING.match(line)
        if line.startswith("## "):
            in_new_release = (
                heading is not None
                and tuple(int(part) for part in heading.groups()) > BASE_VERSION
            )
        if item and (line.startswith(" ") and line.strip()):
            item.append(line.strip())
            continue
        if item:
            entries.append(" ".join(item))
            item = []
        if in_new_release and line.startswith("- "):
            item = [line[2:].strip()]
    return entries


def entries_without_commit_link(changelog: str) -> list[str]:
    """The entries of the new release sections that do not end with a commit link."""
    bad = []
    for entry in release_entries(changelog):
        link = COMMIT_LINK.search(entry)
        if link is None or not link.group(2).startswith(link.group(1)):
            bad.append(entry)
    return bad


def find_trailers(message: str) -> list[tuple[str, bool]]:
    """The `Data-Version` trailers of a message, each with "is in the last paragraph".

    A trailer is in a paragraph after the subject: it starts the paragraph, or the
    paragraph starts with another footer, as git-cliff reads footers (Conventional
    Commits 1.0.0, rules 8 to 10). A line inside a paragraph of text is not a trailer.
    """
    paragraphs = [p.split("\n") for p in re.split(r"\n\s*\n", message.strip("\n"))]
    found = []
    for index, lines in enumerate(paragraphs[1:], start=1):
        starts_with_footer = bool(FOOTER_LINE.match(lines[0]))
        for position, line in enumerate(lines):
            if TRAILER_START.match(line) and (position == 0 or starts_with_footer):
                found.append((line, index == len(paragraphs) - 1))
    return found


def layout_problems(message: str) -> list[str]:
    """The reasons why the trailers of one message are not alone in its last paragraph."""
    trailers = find_trailers(message)
    found = []
    if len(trailers) > 1:
        found.append(
            "more than one trailer: the draft reads only the first. Fix: keep one."
        )
    found += [
        f"trailer `{line}` is not in the last paragraph. Fix: move it there."
        for line, last in trailers
        if not last
    ]
    return found


def form_problem(trailer: str) -> str | None:
    """The reason why a trailer does not have the form `Data-Version: X.Y.Z <change>`."""
    if TRAILER_FORM.match(trailer):
        return None
    return f"trailer `{trailer}` has a wrong form, {TRAILER_FORM_HELP}."


def place_problem(version: str, before: str | None, after: str | None) -> str | None:
    """The reason why a commit with this trailer version does not set `SCHEMA_VERSION`."""
    if after == version and before != version:
        return None
    return (
        f"`SCHEMA_VERSION` is {before} before and {after} after the commit. Fix: write "
        "the version that the commit sets, or move the trailer to the commit that sets "
        f"{version}."
    )


def git(root: Path, *args: str) -> str:
    """The standard output of a git command run in the root, raising on failure."""
    result = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    )
    return result.stdout


def schema_versions_in(root: Path, revision_range: str) -> set[str]:
    """The values of `SCHEMA_VERSION` in the commits of a range that touch the line."""
    base = schema_version(git(root, "show", f"{BASE_TAG}:{SCHEMA}"))
    commits = git(
        root,
        "log",
        "--format=%H",
        "-G",
        "^SCHEMA_VERSION = ",
        revision_range,
        "--",
        SCHEMA,
    ).split()
    values = {
        schema_version(git(root, "show", f"{commit}:{SCHEMA}")) for commit in commits
    }
    return {value for value in values if value and value != base}


def last_release_commit(root: Path) -> str:
    """The last commit that changed `version` in pyproject.toml."""
    return git(
        root, "log", "-1", "--format=%H", "-G", "^version = ", "--", "pyproject.toml"
    ).strip()


def draft(root: Path) -> str:
    """The git-cliff draft of the history after the base tag."""
    result = subprocess.run(
        ["git-cliff", f"{BASE_TAG}..HEAD", "--tag", DRAFT_TAG],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def schema_value_at(root: Path, revision: str) -> str | None:
    """The value of `SCHEMA_VERSION` at a revision, None when the file is not there."""
    try:
        return schema_version(git(root, "show", f"{revision}:{SCHEMA}"))
    except subprocess.CalledProcessError:
        return None


def cliff_commits(root: Path) -> list[tuple[str, str]]:
    """The id and the message of each commit after the base tag, as the draft reads it."""
    result = subprocess.run(
        ["git-cliff", f"{BASE_TAG}..HEAD", "--context"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return [
        (commit["id"], commit["raw_message"])
        for release in json.loads(result.stdout)
        for commit in release["commits"]
    ]


def trailer_problems(root: Path, base: str | None) -> list[str]:
    """The problems of the `Data-Version` trailers after the base tag.

    The commits after `base` are judged as one change: a trailer passes when a
    commit of the branch sets its version. Other commits are judged alone, and
    their messages add the fix for a commit of main, whose text cannot change.
    """
    commits = cliff_commits(root)
    values = {
        commit: (schema_value_at(root, f"{commit}^"), schema_value_at(root, commit))
        for commit, _ in commits
    }
    branch: set[str] = set()
    branch_values: set[str] = set()
    if base:
        branch = set(git(root, "rev-list", f"{base}..HEAD").split())
        branch_values = {
            after
            for commit, (before, after) in values.items()
            if commit in branch and after and after != before
        }
    found = []
    for commit, message in commits:
        reasons = layout_problems(message)
        for trailer, _ in find_trailers(message):
            reason = form_problem(trailer)
            version = trailer.split(" ")[1] if reason is None else ""
            before, after = values[commit]
            if reason is None and commit in branch:
                if version not in branch_values:
                    reason = (
                        f"trailer `{trailer}`: no commit of the branch sets"
                        f" `SCHEMA_VERSION` to {version}; the branch sets"
                        f" {sorted(branch_values, key=version_key)}. Fix: write the"
                        f" same version in the trailer and in {SCHEMA}, or remove the"
                        " trailer."
                    )
            elif reason is None:
                place = place_problem(version, before, after)
                reason = place and f"trailer `{trailer}`: {place}"
            if reason:
                reasons.append(reason)
        main_fix = "" if commit in branch else f" {MAIN_COMMIT_FIX}"
        found += [f"Commit {commit[:7]}: {reason}{main_fix}" for reason in reasons]
    return found


def problems(root: Path, base: str | None = None) -> list[str]:
    """The problems of the changelog and of the commit trailers, as messages."""
    found = []
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    for version in missing_data_versions(
        schema_versions_in(root, f"{BASE_TAG}..HEAD"), draft(root)
    ):
        found.append(
            f"Data {version}: no data entry in the git-cliff draft. Fix: write "
            f"`Data-Version: {version} <change>` in the last paragraph of the message of "
            "the commit that sets this version, or, if the commit is on main, in a "
            "`commit_preprocessors` line of cliff.toml."
        )
    release = last_release_commit(root)
    if release:
        for version in missing_data_versions(
            schema_versions_in(root, f"{BASE_TAG}..{release}"), changelog
        ):
            found.append(
                f"Data {version}: no data entry in CHANGELOG.md. Fix: copy the entry "
                f"from the output of `uv run git-cliff {BASE_TAG}..HEAD` to the section "
                "of its release."
            )
    for entry in entries_without_commit_link(changelog):
        found.append(
            f'No commit link at the end of the entry "{entry}". Fix: end the entry in '
            f"CHANGELOG.md with ([`<first 7 characters>`]({COMMIT_URL}<full commit id>))."
        )
    return found + trailer_problems(root, base)


def pull_request_base(root: Path, argument: str | None) -> str | None:
    """The base of the pull request: the argument, else the merge base with its branch.

    Raises:
        LookupError: The revision or the base branch is not in the clone.
    """
    base_ref = os.environ.get("GITHUB_BASE_REF")
    try:
        if argument:
            return git(root, "rev-parse", argument).strip()
        if base_ref:
            return git(root, "merge-base", f"origin/{base_ref}", "HEAD").strip()
    except subprocess.CalledProcessError:
        missing = argument or f"origin/{base_ref}"
        raise LookupError(
            f"Cannot find the base of the pull request: {missing}; "
            "fetch it or pass a revision."
        ) from None
    return None


def main() -> int:
    """Print the problems of the changelog check and give the exit status."""
    try:
        base = pull_request_base(ROOT, sys.argv[1] if len(sys.argv) > 1 else None)
    except LookupError as error:
        print(error)
        return 1
    if base:
        print(f"Base of the pull request: {base}")
    found = problems(ROOT, base)
    for problem in found:
        print(problem)
    if not found:
        print("The changelog check passed.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
