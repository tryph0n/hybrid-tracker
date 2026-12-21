import pytest

from tracker.text import strip_marks


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Zürich", "Zurich"),
        ("ﬁn", "fin"),
        ("Łódź", "Łodz"),
        ("plain", "plain"),
    ],
    ids=["accent", "compatibility form", "kept letter with no mark", "no mark"],
)
def test_strip_marks(text, expected):
    assert strip_marks(text) == expected
