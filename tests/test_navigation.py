"""The look-up of a page of the navigation by its address path."""

from streamlit.testing.v1 import AppTest


def look_up(url_path):
    """Run `page_of` in a script run, where `st.Page` is built, and keep what it gives."""
    import streamlit as st

    from app import navigation

    try:
        page = navigation.page_of(None, url_path)  # type: ignore[arg-type]
    except KeyError:
        st.session_state["found"] = "KeyError"
    else:
        st.session_state["found"] = (page.url_path, page.title)


def found(url_path):
    at = AppTest.from_function(look_up, args=(url_path,)).run()
    assert not at.exception
    return at.session_state["found"]


def test_the_overview_is_found_by_its_address_constant():
    from app import page_overview

    url_path, title = found(page_overview.URL_PATH)

    assert url_path == ""
    assert title == str(page_overview.TITLE)


def test_an_unknown_address_path_raises_key_error():
    assert found("no-such-page") == "KeyError"


def test_the_empty_address_path_is_still_the_overview():
    from app import page_overview

    assert found("")[1] == str(page_overview.TITLE)
