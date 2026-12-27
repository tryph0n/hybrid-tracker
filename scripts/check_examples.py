"""Run each example of docs/load-the-data.md as a reader does, on the published data.

The tests run the Python examples on a small local copy of the dataset. Only this
script shows that the Hub serves the addresses and the tag of the page, that
DuckDB gets its extension, and that the REST service answers. It needs the
network, so no check of a pull request runs it: the data run does each day.

A REST service that does not answer gives a warning and not a failure, because
nothing in the project can correct it.

Usage (from the repository root):
    uv run python scripts/check_examples.py
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from tracker.paths import ROOT

PAGE = ROOT / "docs" / "load-the-data.md"
BLOCK = re.compile(
    r"^ *(?P<fence>`{3,}|~{3,})(?P<language>[^\n]*)\n(?P<code>.*?)^ *(?P=fence) *$",
    re.MULTILINE | re.DOTALL,
)
COMMANDS = {"python": [sys.executable, "-c"], "bash": ["bash", "-ec"]}
"""How to run an example of each language."""

CURL_SETTINGS = """\
silent
show-error
fail
max-time = 30
retry = 5
retry-delay = 10
retry-max-time = 200
write-out = "%{stderr}%{http_code}"
"""
"""The time limit and the retries of each `curl` example, which the page does not show."""

NO_CONNECTION = (7, 28, 52, 56)
"""The `curl` exit codes of a refused connection, a timeout, an empty answer and a broken connection."""
BUSY = ("429", "500", "502", "503", "504")
"""The HTTP codes of a service that has an internal error, is down or takes no more requests."""
TIMEOUT = 300
"""The time limit of one example, in seconds."""
TIMEOUT_STATUS = 124
"""The exit code of the command `timeout` for a program that it stops."""


def examples_of(page: str) -> list[tuple[str, str]]:
    """The language and the code of each code block of a Markdown page, in order.

    Raises:
        ValueError: A block has a language that this script cannot run, so
            nothing would test it.
    """
    examples = []
    for block in BLOCK.finditer(page):
        language = block["language"].strip()
        if language not in COMMANDS:
            raise ValueError(f"no way to run an example in {language!r}")
        examples.append((language, textwrap.dedent(block["code"])))
    return examples


def run(language: str, code: str, home: Path) -> subprocess.CompletedProcess[str]:
    """Run an example with no token and no cached file, in an empty home folder.

    An example that does not end in time gives a failed result that says so.
    """
    (home / ".curlrc").write_text(CURL_SETTINGS, encoding="utf-8")
    env = os.environ | {
        "HOME": str(home),
        "CURL_HOME": str(home),
        "HF_HOME": str(home / "huggingface"),
        "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
    }
    command = [*COMMANDS[language], code]
    try:
        return subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            cwd=home,
            env=env,
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        late = f"The example did not end in {TIMEOUT} seconds."
        return subprocess.CompletedProcess(command, TIMEOUT_STATUS, stderr=late)


def no_answer(result: subprocess.CompletedProcess[str]) -> bool:
    """Whether a `curl` example failed because the service is down, busy or too slow."""
    return result.returncode in NO_CONNECTION or (
        result.returncode != 0 and result.stderr.endswith(BUSY)
    )


def fault_of(language: str, result: subprocess.CompletedProcess[str]) -> str | None:
    """What is wrong with the result of an example, or None when it gives data."""
    if result.returncode != 0:
        return "\n".join(result.stderr.splitlines()[-5:])
    if language == "bash":
        try:
            answer = json.loads(result.stdout)
        except json.JSONDecodeError:
            return "The answer is not JSON."
        if not answer.get("rows"):
            return "The answer has no row."
    if not result.stdout.strip():
        return "The example prints nothing."
    return None


def main() -> int:
    """Run each example of the page and give the exit status."""
    examples = examples_of(PAGE.read_text(encoding="utf-8"))
    failed = 0
    for number, (language, code) in enumerate(examples, start=1):
        with tempfile.TemporaryDirectory() as home:
            result = run(language, code, Path(home))
        label = f"Example {number} of {PAGE.name} ({language})"
        fault = fault_of(language, result)
        if fault is None:
            print(f"{label}: OK")
        elif language == "bash" and no_answer(result):
            print(f"::warning::{label}: the service gives no answer. {fault}")
        else:
            failed += 1
            print(f"::error::{label} fails:\n{code}\n{fault}")
    return 1 if failed or not examples else 0


if __name__ == "__main__":
    sys.exit(main())
