"""The view state: the one object that holds the page, the filters and the language."""

from collections.abc import Mapping
from dataclasses import dataclass, field

import streamlit as st

from tracker.display import i18n
from tracker.display.views import Filters

SESSION_KEY = "view"


@dataclass
class ViewState:
    """What a visitor looks at. The entry point and the pages read and write it.

    Attributes:
        page: The `url_path` of the page that runs, empty for the default page,
            which Streamlit serves at the root.
        filters: The values of the sidebar filters, None before the sidebar is drawn.
        countries: The countries picked in the Countries filter, as picked.
        query: The query string that restores the filters, as `share_query` gives it.
        unfiltered: True when no filter is on: the state in which the button
            "Reset filters" is disabled.
        default_filters: The filters of the sidebar at their defaults.
        month_note: The note on the dates known to the month or year only, empty
            when the period needs none.
        language: The language code of the page.
    """

    page: str = ""
    filters: Filters | None = None
    countries: list[str] = field(default_factory=list)
    query: str = ""
    unfiltered: bool = True
    default_filters: Filters | None = None
    month_note: str = ""
    language: str = i18n.DEFAULT_LANGUAGE


def view_state() -> ViewState:
    """Return the view state of the session, made on first use."""
    if SESSION_KEY not in st.session_state:
        st.session_state[SESSION_KEY] = ViewState()
    return st.session_state[SESSION_KEY]


def set_filters(values: Mapping[str, str | list[str]]) -> None:
    """Write filter values into the session, each under the key of its widget: a list is copied."""
    for key, value in values.items():
        st.session_state[key] = list(value) if isinstance(value, list) else value
