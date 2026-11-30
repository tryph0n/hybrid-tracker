"""A scratch git repository with a fixed identity, for the changelog tests."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import ROOT

CLIFF = Path(sys.executable).parent / "git-cliff"
PYPROJECT = '[project]\nname = "x"\nversion = "{}"\n'


def run_git(repo: Path, *args: str) -> str:
    """Run git in the repository, with a fixed identity, and give its output."""
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.org",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.org",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "PATH": os.environ["PATH"],
    }
    result = subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return result.stdout.strip()


def commit_file(repo: Path, name: str, text: str, message: str) -> str:
    """Write a file, commit it and give the commit id."""
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    run_git(repo, "add", name)
    run_git(repo, "commit", "-m", message)
    return run_git(repo, "rev-parse", "HEAD")


def new_repo(path: Path) -> Path:
    """A repository with the settings of the project and the tag v0.1.0."""
    path.mkdir(parents=True, exist_ok=True)
    run_git(path, "init", "-q", "-b", "main")
    shutil.copy(ROOT / "cliff.toml", path / "cliff.toml")
    commit_file(path, "pyproject.toml", PYPROJECT.format("0.1.0"), "chore: start")
    commit_file(path, "src/tracker/schema.py", "COLUMNS = []\n", "chore: schema")
    commit_file(path, "CHANGELOG.md", "# Changelog\n", "chore: changelog")
    run_git(path, "tag", "v0.1.0")
    return path


def draft(repo: Path, tag: str = "v0.2.0") -> str:
    """The draft of the commits after v0.1.0."""
    result = subprocess.run(
        [str(CLIFF), "v0.1.0..HEAD", "--tag", tag],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout
