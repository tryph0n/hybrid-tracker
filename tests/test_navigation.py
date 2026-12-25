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


def filter_use_of_every_page():
    """Run `uses_filters` on the address path of each page that `pages` builds."""
    import streamlit as st

    from app import navigation

    st.session_state["use"] = {
        page.url_path: navigation.uses_filters(page.url_path)
        for page in navigation.pages(None)  # type: ignore[arg-type]
    }


def test_only_data_credits_about_and_privacy_use_no_filter():
    from app import page_about, page_credits, page_data, page_privacy

    at = AppTest.from_function(filter_use_of_every_page).run()
    assert not at.exception

    use = at.session_state["use"]

    assert {path for path, uses in use.items() if not uses} == {
        page_data.URL_PATH,
        page_credits.URL_PATH,
        page_about.URL_PATH,
        page_privacy.URL_PATH,
    }
