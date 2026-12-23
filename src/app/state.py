"""The view state: the one object that holds the page, the filters and the language."""

from collections.abc import Mapping
from dataclasses import dataclass, field

import streamlit as st

from tracker.display import i18n
from tracker.display.views import Filters

SESSION_KEY = "view"

TOKEN_PARAM = "go"
"""The address parameter that holds the one-time token of a link that changes filters."""

TOKEN_COUNTER_KEY = "link_token_counter"
"""The session key of the highest token that the session has used."""


@dataclass
class ViewState:
    """What a visitor looks at. The entry point and the pages read and write it.

    Attributes:
        page: The `url_path` of the page that runs, empty for the default page,
            which Streamlit serves at the root.
        filters: The values of the sidebar filters, None before the sidebar is drawn.
        countries: The countries picked in the Countries filter, as picked.
        query: The query string that restores the filters, as `share_query` gives it.
        values: The value of each sidebar filter by its key, empty before the
            sidebar is drawn.
        published: The sources that the data holds, in the source order, empty
            before the sidebar is drawn.
        unfiltered: True when no filter is on: the state in which the button
            "Reset filters" is disabled.
        default_filters: The filters of the sidebar at their defaults.
        language: The language code of the page.
    """

    page: str = ""
    filters: Filters | None = None
    countries: list[str] = field(default_factory=list)
    query: str = ""
    values: dict[str, str | list[str]] = field(default_factory=dict)
    published: list[str] = field(default_factory=list)
    unfiltered: bool = True
    default_filters: Filters | None = None
    language: str = i18n.DEFAULT_LANGUAGE


def view_state() -> ViewState:
    """Return the view state of the session, made on first use."""
    if SESSION_KEY not in st.session_state:
        st.session_state[SESSION_KEY] = ViewState()
    return st.session_state[SESSION_KEY]


def page_view() -> tuple[ViewState, Filters]:
    """Return the view state and its filters, for a page that the entry point runs after the sidebar."""
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    return view, view.filters


def set_filters(values: Mapping[str, str | list[str]]) -> None:
    """Write filter values into the session, each under the key of its widget: a list is copied."""
    for key, value in values.items():
        st.session_state[key] = list(value) if isinstance(value, list) else value


def next_link_token() -> str:
    """Return a token that this session has not used: the link that carries it applies its filters."""
    return str(st.session_state.get(TOKEN_COUNTER_KEY, 0) + 1)


def token_is_new(raw: str, highest: int) -> bool:
    """Tell whether the value of the token parameter is a number above the highest token used.

    Args:
        raw: The value of the parameter, empty when the address has none.
        highest: The highest token that the session has used, 0 for none.
    """
    return raw.isascii() and raw.isdigit() and int(raw) > highest


def use_link_token() -> bool:
    """Tell whether the address holds a token that this session has not used, and count it as used.

    A token is a number above the highest one used. The address of a click on a
    link that changes filters carries a new one. Back and forward bring a used
    one, a click on the menu brings none, and any other value (not a number, or
    not above the counter) counts as used: the filters of the session stay. The
    sidebar calls it once for each run, before it draws its filters.
    """
    raw = st.query_params.get(TOKEN_PARAM, "")
    if not token_is_new(raw, st.session_state.get(TOKEN_COUNTER_KEY, 0)):
        return False
    st.session_state[TOKEN_COUNTER_KEY] = int(raw)
    return True
