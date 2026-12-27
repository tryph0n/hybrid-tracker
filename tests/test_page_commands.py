"""The commands that the pages of the menu group "Run the project" give exist as written.

A person copies them during an incident, so a stale one is found too late.
"""

import argparse
import re
import shlex

import pytest
from conftest import ROOT
from workflow_helpers import WORKFLOWS, workflow

from tracker import cli

COMMAND = re.compile(
    r"(?P<inline>`)?(?:\w+=\S+\s+)*"
    r"(?P<command>(?:uv\s+run\s+(?:-\S+\s+)*tracker|gh\s+secret\s+set|gh\s+workflow\s+run)\b"
    r"(?(inline)[^`]*|[^\n]*))"
)
"""A command, with the variables before it left out. Inline code ends at its backtick and
can hold a line break; a line of a code block ends with the line."""
PLACEHOLDERS = {"<name>": "eodi"}
"""A valid value for each placeholder that a page writes in a command."""


def pages():
    """The pages of the menu group "Run the project"."""
    index = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    [group] = re.findall(
        r":caption: Run the project\n:hidden:\n\n(.+?)\n```", index, re.DOTALL
    )
    return [ROOT / "docs" / f"{name}.md" for name in group.splitlines()]


def commands_of(text):
    """The words of each command of a page, with a value for each placeholder."""
    for placeholder, value in PLACEHOLDERS.items():
        text = text.replace(placeholder, value)
    return [
        tuple(shlex.split(match["command"], comments=True))
        for match in COMMAND.finditer(text.replace("\\\n", " "))
    ]


def gh_parser():
    """The parser of the `gh` commands, with the names that the workflow files hold."""
    parser = argparse.ArgumentParser(prog="gh")
    groups = parser.add_subparsers(required=True)
    secret = groups.add_parser("secret").add_subparsers(required=True).add_parser("set")
    texts = [path.read_text(encoding="utf-8") for path in WORKFLOWS]
    secret.add_argument("name", choices=re.findall(r"secrets\.(\w+)", "\n".join(texts)))
    run = groups.add_parser("workflow").add_subparsers(required=True).add_parser("run")
    files = run.add_subparsers(required=True)
    for path in WORKFLOWS:
        triggers = workflow(path.name)[True]
        if "workflow_dispatch" in triggers:
            inputs = (triggers["workflow_dispatch"] or {}).get("inputs", {})
            files.add_parser(path.name).add_argument(
                "-f",
                action="append",
                type=lambda field: field.partition("=")[0],
                choices=list(inputs),
            )
    return parser


def check(words):
    """Stops with the error of a parser when the command does not exist as written."""
    if words[0] == "gh":
        gh_parser().parse_args(words[1:])
    else:
        cli.build_parser().parse_args(words[words.index("tracker") + 1 :])


COMMANDS = [
    pytest.param(words, id=f"{page.stem}: {' '.join(words)}")
    for page in pages()
    for words in sorted(set(commands_of(page.read_text(encoding="utf-8"))))
]


def test_the_pages_give_commands():
    assert COMMANDS


@pytest.mark.parametrize("words", COMMANDS)
def test_each_command_of_the_pages_exists_as_written(words):
    check(words)


def test_a_command_is_read_in_inline_code_and_in_a_code_block():
    page = """
Run `TRACKER_STORE=hf uv run tracker
rebuild <name> --allow-shrink`, then `gh secret set HEARTBEAT_URL`.

```bash
uv run --no-sync tracker build \\
  --out /tmp/a   # the tables
gh workflow run data.yml
```
"""
    assert commands_of(page) == [
        ("uv", "run", "tracker", "rebuild", "eodi", "--allow-shrink"),
        ("gh", "secret", "set", "HEARTBEAT_URL"),
        ("uv", "run", "--no-sync", "tracker", "build", "--out", "/tmp/a"),
        ("gh", "workflow", "run", "data.yml"),
    ]


@pytest.mark.parametrize(
    ("command", "refused"),
    [
        ("uv run tracker build --folder /tmp/a", "--folder"),
        ("gh secret set RENDER_TOKEN", "RENDER_TOKEN"),
        ("gh workflow run daily.yml", "daily.yml"),
        ("gh workflow run deploy.yml", "deploy.yml"),
        ("gh workflow run data.yml -f daily=true", "daily"),
    ],
    ids=["tracker", "secret", "file", "no manual start", "input"],
)
def test_a_command_that_does_not_exist_is_refused(command, refused, capsys):
    [words] = commands_of(command)
    with pytest.raises(SystemExit):
        check(words)
    assert refused in capsys.readouterr().err
