"""The coverage badge file of scripts/write_coverage_badge.py."""

import importlib.util
import json

import pytest
from conftest import ROOT

spec = importlib.util.spec_from_file_location(
    "write_coverage_badge", ROOT / "scripts" / "write_coverage_badge.py"
)
write_coverage_badge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(write_coverage_badge)


def run(tmp_path, text):
    """Run the script on a figure file with this text (None for no file)."""
    figure = tmp_path / "coverage.json"
    if text is not None:
        figure.write_text(text, encoding="utf-8")
    out = tmp_path / "badges" / "coverage.json"
    write_coverage_badge.main(figure, out)
    return json.loads(out.read_text(encoding="utf-8"))


def test_a_figure_gives_the_percent_rounded_down_in_green(tmp_path):
    text = json.dumps({"totals": {"percent_covered": 94.99}})
    assert run(tmp_path, text) == {
        "schemaVersion": 1,
        "label": "coverage",
        "message": "94%",
        "color": "brightgreen",
    }


@pytest.mark.parametrize(
    "text",
    [None, "not json", "{}", '{"totals": {"percent_covered": null}}'],
    ids=["no-file", "not-json", "no-total", "null-total"],
)
def test_no_usable_figure_gives_an_unknown_grey_badge_and_no_error(tmp_path, text):
    assert run(tmp_path, text) == {
        "schemaVersion": 1,
        "label": "coverage",
        "message": "unknown",
        "color": "lightgrey",
    }
