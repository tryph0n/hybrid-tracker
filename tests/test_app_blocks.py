"""The shared button to the Events page, at the level of the session."""

from streamlit.testing.v1 import AppTest


def request_script() -> None:
    import streamlit as st

    from app import blocks
    from app.state import view_state

    view_state().page = "countries"
    blocks.request_events_page({"period": "30d", "countries": ["FR"]})
    st.write("done")


def test_a_click_writes_a_string_filter_as_a_string_and_a_list_filter_as_a_list_and_notes_its_page():
    at = AppTest.from_function(request_script).run()

    assert not at.exception, [error.value for error in at.exception]
    assert at.session_state["period"] == "30d"
    assert at.session_state["countries"] == ["FR"]
    assert at.session_state["events_requested_from"] == "countries"
