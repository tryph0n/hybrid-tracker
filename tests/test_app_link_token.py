"""The one-time token of a link that changes filters, run with AppTest.

A session ignores the filters of the address, except on a run whose address holds
a token that the session has not used yet (`state.use_link_token`). The filter
rules of an address (a default for a missing filter, a value that is no option
dropped, an empty list) are those of a new session and have their own tests.
"""

import pytest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    clear_streamlit_cache,
    fake_hub,
    open_address,
    overview_at,
)

from tracker.schema import DOMAINS

EVENTS = calc_hash("events")


def test_an_address_with_a_new_token_sets_the_eight_filters_and_a_filter_it_does_not_name_takes_its_default(
    sample_data_dir,
):
    at = overview_at()
    at.multiselect(key="domains").set_value(["air"]).run()
    at.multiselect(key="statuses").set_value(["confirmed"]).run()
    at.multiselect(key="countries").set_value(["PL"]).run()

    open_address(at, EVENTS, "period=30d&sources=eodi&actors=&go=1&where=all")

    assert at.selectbox(key="period").value == "30d"
    assert at.multiselect(key="sources").value == ["eodi"]
    assert at.multiselect(key="actors").value == []
    assert at.multiselect(key="domains").value == DOMAINS
    assert at.multiselect(key="statuses").value == ["confirmed", "unconfirmed"]
    assert at.multiselect(key="countries").value == []


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("period=30d&where=all", id="no-token-the-menu"),
        pytest.param("period=30d&go=abc&where=all", id="not-a-number"),
        pytest.param("period=30d&go=&where=all", id="empty"),
        pytest.param("period=30d&go=0&where=all", id="not-above-the-counter"),
        pytest.param("period=30d&go=-1&where=all", id="negative"),
    ],
)
def test_an_address_with_no_valid_new_token_keeps_the_filters_of_the_session(
    sample_data_dir, query
):
    at = overview_at()
    at.selectbox(key="period").set_value("12m").run()

    open_address(at, EVENTS, query)

    assert at.selectbox(key="period").value == "12m"


def test_an_address_with_a_used_token_keeps_the_filters_of_the_session_as_back_does(
    sample_data_dir,
):
    at = overview_at()
    open_address(at, EVENTS, "period=30d&go=5&where=all")
    assert at.selectbox(key="period").value == "30d"
    at.selectbox(key="period").set_value("12m").run()

    open_address(at, EVENTS, "period=30d&go=5&where=all")
    assert at.selectbox(key="period").value == "12m"
    open_address(at, EVENTS, "period=90d&go=4&where=all")
    assert at.selectbox(key="period").value == "12m"

    open_address(at, EVENTS, "period=90d&go=6&where=all")
    assert at.selectbox(key="period").value == "90d"
