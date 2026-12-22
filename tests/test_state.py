"""The token of a link that changes filters, as a plain function."""

import pytest

from app.state import token_is_new


@pytest.mark.parametrize(
    ("raw", "highest", "expected"),
    [
        pytest.param("1", 0, True, id="new-first-token"),
        pytest.param("6", 5, True, id="new-one-above-the-counter"),
        pytest.param("5", 5, False, id="used-equal-to-the-counter"),
        pytest.param("4", 5, False, id="used-below-the-counter"),
        pytest.param("0", 0, False, id="zero-is-never-new"),
        pytest.param("", 0, False, id="no-token-the-menu"),
        pytest.param("abc", 0, False, id="not-a-number"),
        pytest.param("-1", 0, False, id="negative"),
        pytest.param("1.5", 0, False, id="not-an-integer"),
        pytest.param("٣", 0, False, id="non-ascii-digit"),
    ],
)
def test_a_token_is_new_only_when_it_is_a_number_above_the_highest_one_used(
    raw, highest, expected
):
    assert token_is_new(raw, highest) is expected
