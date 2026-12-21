import pytest

from tracker.summary import section


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ([], "### Title\n\n"),
        (["- a", "", "tail"], "### Title\n\n- a\n\ntail\n"),
    ],
    ids=["no line", "lines with a blank line"],
)
def test_section_text(lines, expected):
    assert section("Title", lines) == expected
