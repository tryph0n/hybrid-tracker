"""The diagram finder and the version read of scripts/check_mermaid.py."""

import importlib.util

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
