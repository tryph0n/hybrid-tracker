"""Check that the changelog names each data version and links each entry to its commit.

Run from the repository root, with the full git history:

    uv run python scripts/check_changelog.py

It fails when:

- a value that `SCHEMA_VERSION` takes after the tag `v0.1.0` has no data entry in
  the git-cliff draft of the history after that tag;
- a value that `SCHEMA_VERSION` takes in a commit up to the last commit that changed
  `version` in `pyproject.toml` has no data entry in `CHANGELOG.md`;
- an entry of a release section newer than 0.1.0 does not end with a commit link.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_TAG = "v0.1.0"
BASE_VERSION = (0, 1, 0)
DRAFT_TAG = "v0.0.0"
SCHEMA = "src/tracker/schema.py"

DATA_ENTRY = re.compile(r"\*\*\[Data (\d+\.\d+\.\d+)\]")
SCHEMA_VERSION = re.compile(r'^SCHEMA_VERSION = "([^"]+)"', re.MULTILINE)
RELEASE_HEADING = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)\]")
COMMIT_LINK = re.compile(
    r"\(\[`([0-9a-f]{7})`\]\(https://github\.com/tryph0n/hybrid-tracker/commit/"
    r"([0-9a-f]{40})\)\)$"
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


def git(root: Path, *args: str) -> str:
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


def problems(root: Path) -> list[str]:
    found = []
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    for version in missing_data_versions(
        schema_versions_in(root, f"{BASE_TAG}..HEAD"), draft(root)
    ):
        found.append(f"Data {version}: no data entry in the git-cliff draft")
    release = last_release_commit(root)
    if release:
        for version in missing_data_versions(
            schema_versions_in(root, f"{BASE_TAG}..{release}"), changelog
        ):
            found.append(f"Data {version}: no data entry in CHANGELOG.md")
    for entry in entries_without_commit_link(changelog):
        found.append(f"No commit link at the end of the entry: {entry}")
    return found


def main() -> int:
    found = problems(ROOT)
    for problem in found:
        print(problem)
    if not found:
        print("The changelog check passed.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
