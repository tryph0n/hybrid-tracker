"""The pages of the dashboard and their navigation."""

from functools import partial

import streamlit as st

from app import cache, page_overview


def pages(loaded: cache.Loaded) -> list[st.Page]:
    """Return the pages of the navigation, the first one is the default.

    A new page adds one `st.Page` here: its `url_path` is unique, has no `/`
    and is the same in every language.

    Args:
        loaded: The published data, which each page reads.
    """
    return [
        st.Page(
            partial(page_overview.render, loaded),
            title=str(page_overview.TITLE),
            url_path=page_overview.URL_PATH,
            default=True,
        )
    ]
