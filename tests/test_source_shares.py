"""The two tables that compare the sources on the Data and method page."""

import pytest

from app.source_shares import share_text


@pytest.mark.parametrize(
    ("fraction", "text"),
    [
        pytest.param(0.0, "0%", id="no-event"),
        pytest.param(0.0004, "0.0%", id="a-few-events"),
        pytest.param(0.9996, "100.0%", id="all-but-a-few-events"),
        pytest.param(1.0, "100%", id="all-events"),
    ],
)
def test_a_share_has_no_decimal_only_when_no_event_or_every_event_has_the_value(
    fraction, text
):
    assert share_text(fraction) == text
