"""The address paths of the pages of the app, read from the app."""

from streamlit.testing.v1 import AppTest


def read_paths() -> None:
    """Run in a script run, where `st.Page` can be built, and keep the paths."""
    import streamlit as st

    from app import navigation

    st.session_state["paths"] = [page.url_path for page in navigation.pages(None)]  # type: ignore[arg-type]


def page_paths() -> list[str]:
    """Return the address path of each page of the navigation, empty for the Overview."""
    at = AppTest.from_function(read_paths).run()
    assert not at.exception
    return list(at.session_state["paths"])
