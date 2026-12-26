"""The controls of the Incidents and Countries affected pages that the Reset filters button sets back.

They are part of the start view, and each one keeps its value in the session
after a visit to another page. The sidebar is drawn before the page runs, so
this module reads them the way their page does on its next draw.
"""

import streamlit as st

from app.filter_query import filter_defaults
from app.state import set_filters
from tracker.addresses import WHERE_PARAM
from tracker.display.pages import COUNTRIES_PATH, INCIDENTS_PATH
from tracker.display.views import WHERE_PARTS
from tracker.schema import EUROPEAN_STATES

WHERE_KEY = WHERE_PARAM
"""The address parameter and the widget key of the filter by place of the Incidents page."""

WHERE_ALL = "all"
"""The code of the place filter that keeps every incident."""

SEARCH_KEY = "search"
KEPT_SEARCH_KEY = "incidents_kept_search"
KEPT_WHERE_KEY = "incidents_kept_where"
"""The search and the place of the last visit, under keys that no widget owns.

Streamlit deletes the value of a widget that a run does not draw, so the box
and the filter have no value after a visit to another page."""

RESET_ICON = ":material/filter_alt_off:"
"""The icon of the buttons that reset the filters, in the sidebar and next to the filter line."""

COUNTRY_KEY = "country"
"""The key of the selector of the Countries affected page, also its name in the address."""

COUNTRY_CHOSEN_KEY = "country_chosen"
"""The session key of the chosen country: no widget owns it, so it outlasts a page switch."""


def incidents_start() -> tuple[str, str]:
    """Return the search and the place that the Incidents page starts with.

    The address wins when it holds `where` or `search`: a link must open the list
    that its line counts, and a missing parameter gives an empty search or "all".
    Else the values of the last visit come back, or an empty search and "all".
    A place that is not one of the choices gives "all".
    """
    query = st.query_params
    if WHERE_KEY in query or SEARCH_KEY in query:
        search = query.get(SEARCH_KEY, "")
        where = query.get(WHERE_KEY, WHERE_ALL)
    else:
        search = st.session_state.get(KEPT_SEARCH_KEY, "")
        where = st.session_state.get(KEPT_WHERE_KEY, WHERE_ALL)
    return search, where if where in (WHERE_ALL, *WHERE_PARTS) else WHERE_ALL


def incidents_at_default(page: str) -> bool:
    """Tell whether the search and the place are what a new visit shows.

    Args:
        page: The address path of the page that runs.

    Returns:
        True when the search holds no text beyond spaces and the place is "all".
        The value that counts is the one that the Incidents page shows on this run
        (the widgets when the session holds them, else the start values), or on
        its next visit.
    """
    if page == INCIDENTS_PATH and SEARCH_KEY not in st.session_state:
        search, where = incidents_start()
    elif page == INCIDENTS_PATH:
        search = st.session_state[SEARCH_KEY]
        where = st.session_state.get(WHERE_KEY, WHERE_ALL)
    else:
        search = st.session_state.get(KEPT_SEARCH_KEY, "")
        where = st.session_state.get(KEPT_WHERE_KEY, WHERE_ALL)
    return not search.strip() and where == WHERE_ALL


def countries_at_default(page: str) -> bool:
    """Tell whether the Countries affected page starts on the country of its default.

    Args:
        page: The address path of the page that runs.

    Returns:
        False when a choice is kept, also the country with the most incidents:
        a kept choice comes back after a visit to another page, where the
        default would start again. On the Countries affected page, a valid `country` of
        the address, on its first draw, is a choice too.
    """
    if COUNTRY_CHOSEN_KEY in st.session_state:
        return False
    return not (
        page == COUNTRIES_PATH
        and COUNTRY_KEY not in st.session_state
        and st.query_params.get(COUNTRY_KEY) in EUROPEAN_STATES
    )


def at_default(page: str) -> bool:
    """Tell whether the controls of both pages are at their defaults."""
    return incidents_at_default(page) and countries_at_default(page)


def reset() -> None:
    """Set the controls of both pages back, so each page starts as on a first visit.

    The widget values and the address parameters go, because a value left in
    the session or in the address would start the page again. The values of the
    last visit are written back to an empty search and "all".
    """
    for key in (SEARCH_KEY, WHERE_KEY, COUNTRY_KEY, COUNTRY_CHOSEN_KEY):
        st.session_state.pop(key, None)
    for key in (SEARCH_KEY, WHERE_KEY, COUNTRY_KEY):
        if key in st.query_params:
            del st.query_params[key]
    st.session_state[KEPT_SEARCH_KEY] = ""
    st.session_state[KEPT_WHERE_KEY] = WHERE_ALL


def reset_filters(published: list[str]) -> None:
    """Set every filter and the controls of the pages back: runs when the button is clicked.

    The values are written, not deleted: a key that the session does not hold
    would start again from the address, which still holds the old values.

    Args:
        published: The sources that the data holds, in the source order.
    """
    set_filters(filter_defaults(published))
    reset()
