"""The diagram finder and the version read of scripts/check_mermaid.py."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from conftest import ROOT

spec = importlib.util.spec_from_file_location(
    "check_mermaid", ROOT / "scripts" / "check_mermaid.py"
)
check_mermaid = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_mermaid)


def test_diagrams_of_takes_only_mermaid_blocks_and_unescapes_them():
    page = (
        '<pre class="highlight">print(1)</pre>'
        '<pre  class="mermaid">flowchart TB\n  a[&quot;x&lt;br/&gt;y&quot;]</pre>'
        '<pre class="mermaid">graph LR\n  b --&gt; c</pre>'
    )
    assert check_mermaid.diagrams_of(page) == [
        'flowchart TB\n  a["x<br/>y"]',
        "graph LR\n  b --> c",
    ]


def test_pinned_version_reads_conf_and_rejects_a_conf_without_it():
    assert check_mermaid.pinned_version('mermaid_version = "12.4.0"\n') == "12.4.0"
    with pytest.raises(ValueError, match='Fix: write the line `mermaid_version = "'):
        check_mermaid.pinned_version("project = 'x'")


def test_diagrams_are_numbered_per_page(tmp_path):
    (tmp_path / "a.html").write_text(
        '<pre class="mermaid">one</pre><pre class="mermaid">two</pre>'
    )
    (tmp_path / "b.html").write_text('<pre class="mermaid">three</pre>')
    assert check_mermaid.numbered_diagrams(tmp_path) == [
        (Path("a.html"), 1, "one"),
        (Path("a.html"), 2, "two"),
        (Path("b.html"), 1, "three"),
    ]


@pytest.mark.parametrize(
    ("output", "problem", "fix"),
    [
        (
            "Error: Parse error on line 5:\nExpecting 'SQE'",
            "Syntax error in diagram 2 of html/a.html",
            "the text of the diagram",
        ),
        (
            "Error: Could not find Chrome (ver. 1.2.3)",
            "mermaid-cli failed on diagram 2 of html/a.html",
            "npm ci --prefix scripts/mermaid",
        ),
    ],
)
def test_only_a_parser_message_is_a_syntax_error_and_each_failure_names_its_fix(
    output, problem, fix
):
    message = check_mermaid.diagram_problem("diagram 2 of html/a.html", output)
    assert message.startswith(problem)
    assert fix in message.partition("Fix: ")[2]


def make_tool(tmp_path, pin="11.14.0", installed="11.14.0", override="11.14.0"):
    """A check folder and a conf.py; mermaid-cli 11.17.1 declares ^11.14.0."""
    conf = tmp_path / "conf.py"
    conf.write_text(f'mermaid_version = "{pin}"\n')
    for parts, content in (
        (("mermaid",), {"version": installed}),
        (
            ("@mermaid-js", "mermaid-cli"),
            {"version": "11.17.1", "dependencies": {"mermaid": "^11.14.0"}},
        ),
    ):
        package = tmp_path.joinpath("node_modules", *parts, "package.json")
        package.parent.mkdir(parents=True)
        package.write_text(json.dumps(content))
    overrides = {} if override is None else {"overrides": {"mermaid": override}}
    (tmp_path / "package.json").write_text(json.dumps(overrides))
    return conf


LOCKFILE = "npm install --package-lock-only"


@pytest.mark.parametrize(
    ("pinned", "override", "cli_range"),
    [("12.4.0", "12.4.0", "^12.2.0"), ("12.2.0", "12.2.0", "^12.2.0")],
)
def test_pins_that_agree_inside_the_range_give_no_problem(pinned, override, cli_range):
    assert (
        check_mermaid.pin_problem(pinned, override, pinned, "12.2.0", cli_range) is None
    )


@pytest.mark.parametrize(
    ("pinned", "override", "cli_range", "fragment", "fix"),
    [
        ("12.1.0", "12.1.0", "^12.2.0", "needs mermaid ^12.2.0", LOCKFILE),
        ("13.0.0", "13.0.0", "^12.2.0", "needs mermaid ^12.2.0", LOCKFILE),
        ("12.4.0", "12.2.0", "^12.2.0", "is 12.2.0", LOCKFILE),
        ("12.4.0", None, "^12.2.0", "is None", LOCKFILE),
        ("12.4.0", "12.4.0", "latest", "Cannot read the mermaid range", "pin_problem"),
        ("12.4.0", "12.4.0", None, "Cannot read the mermaid range", "pin_problem"),
        ("12.5.0-rc.1", "12.5.0-rc.1", "^12.2.0", "Cannot read the pinned", LOCKFILE),
    ],
)
def test_pin_problem_names_the_pin_or_the_range_that_is_wrong_and_its_fix(
    pinned, override, cli_range, fragment, fix
):
    installed = override or pinned  # npm installs the version of the override
    message = check_mermaid.pin_problem(
        pinned, override, installed, "12.2.0", cli_range
    )
    problem, _, named_fix = message.partition("Fix: ")
    assert fragment in problem
    assert fix in named_fix


def test_main_stops_when_the_pin_is_outside_the_range_of_mermaid_cli(
    tmp_path, monkeypatch, capsys
):
    conf = make_tool(tmp_path, pin="11.16.1", installed="11.16.1", override="11.16.1")
    package = tmp_path / "node_modules" / "@mermaid-js" / "mermaid-cli" / "package.json"
    package.write_text('{"version": "12.2.0", "dependencies": {"mermaid": "^12.2.0"}}')
    (tmp_path / "page.html").write_text('<pre class="mermaid">graph LR\n a --> b</pre>')
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path)

    def no_parse(*args, **kwargs):
        raise AssertionError("parsed with a Mermaid outside the range")

    monkeypatch.setattr(check_mermaid.subprocess, "run", no_parse)
    assert check_mermaid.main() == 1
    out = capsys.readouterr().out
    assert "mermaid-cli 12.2.0" in out
    assert "^12.2.0" in out
    assert "11.16.1" in out


def test_main_stops_when_installed_mermaid_differs_from_the_pin(
    tmp_path, monkeypatch, capsys
):
    conf = make_tool(tmp_path, installed="11.15.0")
    (tmp_path / "page.html").write_text('<pre class="mermaid">graph LR\n a --> b</pre>')
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path)

    def no_parse(*args, **kwargs):
        raise AssertionError("parsed with the wrong Mermaid")

    monkeypatch.setattr(check_mermaid.subprocess, "run", no_parse)
    assert check_mermaid.main() == 1
    out = capsys.readouterr().out
    assert "11.15.0 is installed" in out
    assert "Fix: run `npm ci --prefix scripts/mermaid`" in out


def test_main_parses_each_diagram_of_the_build_and_names_the_build(
    tmp_path, monkeypatch, capsys
):
    conf = make_tool(tmp_path)
    (tmp_path / "html").mkdir()
    (tmp_path / "html" / "page.html").write_text(
        '<pre class="mermaid">graph LR\n a --> b</pre>'
    )
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path / "html")
    parsed = []

    def parse(command, **kwargs):
        parsed.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(check_mermaid.subprocess, "run", parse)
    assert check_mermaid.main() == 0
    assert len(parsed) == 1
    out = capsys.readouterr().out
    assert "of the build html." in out
    assert "parsed 1 of 1 diagrams" in out


def test_main_fails_when_the_build_has_no_diagram(tmp_path, monkeypatch, capsys):
    conf = make_tool(tmp_path)
    (tmp_path / "html").mkdir()
    (tmp_path / "html" / "page.html").write_text('<pre class="highlight">x</pre>')
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path / "html")
    assert check_mermaid.main() == 1
    assert f"No diagram found in {tmp_path / 'html'}" in capsys.readouterr().out


def test_main_names_the_diagram_that_mermaid_cli_refuses(tmp_path, monkeypatch, capsys):
    conf = make_tool(tmp_path)
    (tmp_path / "html").mkdir()
    (tmp_path / "html" / "page.html").write_text(
        '<pre class="mermaid">graph LR\n a --> b</pre>'
    )
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path / "html")

    def refuse(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 1, "", "Error: Parse error on line 1:"
        )

    monkeypatch.setattr(check_mermaid.subprocess, "run", refuse)
    assert check_mermaid.main() == 1
    out = capsys.readouterr().out
    assert "Syntax error in diagram 1 of html/page.html" in out
    assert "parsed 0 of 1 diagrams" in out
