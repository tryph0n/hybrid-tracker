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

UNKNOWN = {
    "schemaVersion": 1,
    "label": "coverage",
    "message": "unknown",
    "color": "lightgrey",
}


def run(tmp_path, text):
    """Run the script on a figure file with this text (None for no file)."""
    figure = tmp_path / "coverage.json"
    if text is not None:
        figure.write_text(text, encoding="utf-8")
    out = tmp_path / "badges" / "coverage.json"
    write_coverage_badge.main(figure, out)
    return json.loads(out.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("percent", "message", "color"),
    [
        (94.99, "94%", "brightgreen"),
        (90.0, "90%", "brightgreen"),
        (89.6, "89%", "yellow"),
    ],
)
def test_a_figure_gives_the_rounded_down_percent_and_a_colour_against_the_floor(
    tmp_path, percent, message, color
):
    text = json.dumps({"totals": {"percent_covered": percent}})
    assert run(tmp_path, text) == {
        "schemaVersion": 1,
        "label": "coverage",
        "message": message,
        "color": color,
    }


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "not json",
        "[]",
        "{}",
        '{"totals": {}}',
        '{"totals": {"percent_covered": "high"}}',
        '{"totals": {"percent_covered": null}}',
        '{"totals": {"percent_covered": NaN}}',
    ],
    ids=[
        "no-file",
        "empty",
        "not-json",
        "list",
        "no-totals",
        "no-percent",
        "text-percent",
        "null-percent",
        "nan-percent",
    ],
)
def test_no_usable_figure_gives_an_unknown_badge_and_no_error(tmp_path, text):
    assert run(tmp_path, text) == UNKNOWN
