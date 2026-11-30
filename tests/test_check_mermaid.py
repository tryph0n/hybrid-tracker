"""The diagram finder and the version read of scripts/check_mermaid.py."""

import importlib.util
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
    conf = (ROOT / "docs" / "conf.py").read_text(encoding="utf-8")
    assert check_mermaid.pinned_version(conf).count(".") == 2
    with pytest.raises(ValueError):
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
    ("output", "expected"),
    [
        ("Error: Parse error on line 5:\nExpecting 'SQE'", True),
        ("Error: Lexical error on line 2.", True),
        ("Error: Could not find Chrome (ver. 1.2.3)", False),
    ],
)
def test_only_a_parser_message_is_a_syntax_error(output, expected):
    assert check_mermaid.is_syntax_error(output) is expected


def test_main_stops_when_installed_mermaid_differs_from_the_pin(
    tmp_path, monkeypatch, capsys
):
    conf = tmp_path / "conf.py"
    conf.write_text('mermaid_version = "11.14.0"\n')
    package = tmp_path / "node_modules" / "mermaid" / "package.json"
    package.parent.mkdir(parents=True)
    package.write_text('{"version": "11.15.0"}')
    (tmp_path / "page.html").write_text('<pre class="mermaid">graph LR\n a --> b</pre>')
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path)

    def no_parse(*args, **kwargs):
        raise AssertionError("parsed with the wrong Mermaid")

    monkeypatch.setattr(check_mermaid.subprocess, "run", no_parse)
    assert check_mermaid.main() == 1
    assert "11.15.0 is installed" in capsys.readouterr().out


def test_main_reads_the_english_and_the_french_build_and_names_both(
    tmp_path, monkeypatch, capsys
):
    conf = tmp_path / "conf.py"
    conf.write_text('mermaid_version = "11.14.0"\n')
    package = tmp_path / "node_modules" / "mermaid" / "package.json"
    package.parent.mkdir(parents=True)
    package.write_text('{"version": "11.14.0"}')
    for name in ("html", "html-fr"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "page.html").write_text(
            '<pre class="mermaid">graph LR\n a --> b</pre>'
        )
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path / "html")
    monkeypatch.setattr(check_mermaid, "FRENCH_HTML", tmp_path / "html-fr")
    parsed = []

    def parse(command, **kwargs):
        parsed.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(check_mermaid.subprocess, "run", parse)
    assert check_mermaid.main() == 0
    assert len(parsed) == 2
    out = capsys.readouterr().out
    assert "of the build html." in out
    assert "of the build html-fr." in out
    assert "parsed 2 of 2 diagrams" in out


def test_main_fails_when_the_french_build_has_no_diagram(tmp_path, monkeypatch, capsys):
    conf = tmp_path / "conf.py"
    conf.write_text('mermaid_version = "11.14.0"\n')
    package = tmp_path / "node_modules" / "mermaid" / "package.json"
    package.parent.mkdir(parents=True)
    package.write_text('{"version": "11.14.0"}')
    (tmp_path / "html").mkdir()
    (tmp_path / "html" / "page.html").write_text('<pre class="mermaid">graph LR</pre>')
    monkeypatch.setattr(check_mermaid, "CONF", conf)
    monkeypatch.setattr(check_mermaid, "TOOL", tmp_path)
    monkeypatch.setattr(check_mermaid, "HTML", tmp_path / "html")
    monkeypatch.setattr(check_mermaid, "FRENCH_HTML", tmp_path / "html-fr")
    assert check_mermaid.main() == 1
    assert "html-fr" in capsys.readouterr().out
