"""The filters of the sidebar."""

from typing import NamedTuple
from urllib.parse import parse_qs, urlencode

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from app import page_controls
from app.cache import SHOWN_NAMES
from app.state import view_state
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    CATEGORY_LABELS,
    DOMAIN_LABELS,
    EVENT_STATUS_LABELS,
    country_name,
)
from tracker.display.views import Filters
from tracker.schema import (
    ATTRIBUTIONS,
    CATEGORIES,
    CATEGORY_DOMAINS,
    DOMAINS,
    EVENT_STATUSES,
)

PERIODS = {"all": None, "12m": 365, "90d": 90, "30d": 30}
"""The days of each period, by the code that the link carries."""

PERIOD_LABELS = {
    "all": lazy_gettext("All time"),
    "12m": lazy_gettext("Last 12 months"),
    "90d": lazy_gettext("Last 90 days"),
    "30d": lazy_gettext("Last 30 days"),
}

PERIOD_SLIDER_KEY = "period_slider"

DEFAULT_STATUSES = ["confirmed", "unconfirmed"]

RESET_KEY = "reset_filters"


class Selection(NamedTuple):
    """What the page reads from the sidebar."""

    filters: Filters
    countries: list[str]
    period_note: DeltaGenerator
    query: str
    unfiltered: bool


def share_query(
    values: dict[str, str | list[str]], defaults: dict[str, str | list[str]]
) -> str:
    """Return the query string that restores the filters, without the defaults.

    A filter at its default has no parameter, as the widget binding removes it
    from the address. A list emptied by the visitor gives an empty parameter,
    which clears the widget when the link is opened.

    Args:
        values: The value of each bound filter, by its key.
        defaults: The default of each bound filter, by its key.

    Returns:
        The encoded query string, empty when every filter is at its default.
    """
    pairs: list[tuple[str, str]] = []
    for key, value in values.items():
        if isinstance(value, list):
            if set(value) == set(defaults[key]):
                continue
            pairs.extend((key, item) for item in value or [""])
        elif value != defaults[key]:
            pairs.append((key, value))
    return urlencode(pairs)


def categories_of(domains: list[str]) -> list[str]:
    """Return every category of the chosen domains, in the order of the schema."""
    return [c for c in CATEGORIES if CATEGORY_DOMAINS[c] in domains]


def filter_defaults(
    published: list[str], domains: list[str] | None = None
) -> dict[str, str | list[str]]:
    """Return the default of each filter, by its key.

    The address binding, the start values and the reset all read these values.

    Args:
        published: The sources that the data holds, in the source order.
        domains: The chosen domains, which give the category options. Every
            domain when None.

    Returns:
        The default of each filter. The default of the Category is every
        category of the chosen domains.
    """
    return {
        "period": "all",
        "sources": published,
        "domains": DOMAINS,
        "categories": categories_of(DOMAINS if domains is None else domains),
        "actors": [],
        "attributions": ATTRIBUTIONS,
        "statuses": DEFAULT_STATUSES,
        "countries": [],
    }


def default_filters(published: list[str]) -> Filters:
    """Return the filters of the sidebar at their defaults.

    Args:
        published: The sources that the data holds, in the source order.
    """
    defaults = filter_defaults(published)
    return Filters.of(
        days=PERIODS[str(defaults["period"])],
        sources=defaults["sources"],
        domains=defaults["domains"],
        categories=defaults["categories"],
        statuses=defaults["statuses"],
        attributions=defaults["attributions"],
        actors=defaults["actors"],
        countries=defaults["countries"],
    )


def is_unfiltered(query: str, page: str) -> bool:
    """Tell whether no filter is on, the state in which "Reset filters" is disabled.

    Args:
        query: The query string of the sidebar filters, from `share_query`.
        page: The address path of the page that runs.
    """
    return not query and page_controls.at_default(page)


def link_value(
    given: list[str] | None, options: list[str], default: str | list[str]
) -> str | list[str]:
    """Return the start value of a filter from what the address gives.

    A value that is not an option is dropped and a repeated value counts once.
    A list with no valid value keeps its default, except for an empty parameter
    (`?sources=`), which empties it.

    Args:
        given: The values of the parameter, None when the address has none.
        options: The values that the filter accepts.
        default: The value of the filter when the address does not name it.
    """
    if given is None:
        return default
    wanted = list(dict.fromkeys(v for v in given if v in options))
    if not isinstance(default, list):
        return wanted[0] if wanted else default
    return wanted if wanted or not any(given) else default


def start_from_link(key: str, options: list[str], default: str | list[str]) -> None:
    """Set the start value of a filter from the address, once for each session.

    The address carries the codes of the values, not their shown names, so a
    link keeps its meaning in any language.

    Args:
        key: The key of the filter, also its name in the address.
        options: The values that the filter accepts.
        default: The value of the filter when the address does not name it.
    """
    if key not in st.session_state:
        given = st.query_params.get_all(key) if key in st.query_params else None
        st.session_state[key] = link_value(given, options, default)


def show_in_address(query: str, keys: list[str]) -> None:
    """Write the filters that are not at their default into the address bar.

    Only the keys of the filters are set or deleted: other parameters stay.

    Args:
        query: The query string of the view, as `share_query` gives it.
        keys: The keys of the filters, which the address may carry.
    """
    wanted = parse_qs(query, keep_blank_values=True)
    for key in keys:
        if key in wanted:
            if st.query_params.get_all(key) != wanted[key]:
                st.query_params[key] = wanted[key]
        elif key in st.query_params:
            del st.query_params[key]


def copy_slider_to_period() -> None:
    """Write the period of the slider to the sidebar Period: runs when it moves."""
    st.session_state["period"] = st.session_state[PERIOD_SLIDER_KEY]


def period_slider() -> None:
    """Draw the period slider, which shares its value with the sidebar Period.

    A widget key names one widget, so the slider has its own key. It takes the
    value of `period` before it is drawn, and its callback writes `period`
    before the script runs, so both controls always show one period.
    """
    st.session_state[PERIOD_SLIDER_KEY] = st.session_state["period"]
    st.select_slider(
        gettext("Period"),
        list(PERIODS),
        format_func=lambda key: str(PERIOD_LABELS[key]),
        key=PERIOD_SLIDER_KEY,
        on_change=copy_slider_to_period,
    )


def select_domain_categories() -> None:
    """Select every category of the chosen domains: runs when the Domain changes."""
    st.session_state["categories"] = categories_of(st.session_state["domains"])


def reset_filters(published: list[str]) -> None:
    """Set every filter and the controls of the pages back: runs when the button is clicked.

    The values are written, not deleted: a key that the session does not hold
    would start again from the address, which still holds the old values.

    Args:
        published: The sources that the data holds, in the source order.
    """
    for key, value in filter_defaults(published).items():
        st.session_state[key] = list(value) if isinstance(value, list) else value
    page_controls.reset()


def render(all_events: pd.DataFrame, published: list[str]) -> Selection:
    """Draw the filters and return their values.

    Args:
        all_events: The prepared events: they give the options of the Actor and
            Countries filters.
        published: The sources that the data holds, in the source order.

    Returns:
        The state of the filters, the countries as picked, the container of
        the Period note, which the page fills when it has the tables, and the
        query string of the view.
    """
    defaults = filter_defaults(published)
    start_from_link("period", list(PERIODS), defaults["period"])
    start_from_link("sources", published, defaults["sources"])
    start_from_link("domains", DOMAINS, defaults["domains"])
    category_options = categories_of(st.session_state["domains"])
    defaults = filter_defaults(published, st.session_state["domains"])
    start_from_link("categories", category_options, defaults["categories"])
    actor_options = sorted(
        {code for codes in all_events["actor_codes"] for code in codes},
        key=country_name,
    )
    start_from_link("actors", actor_options, defaults["actors"])
    start_from_link("attributions", ATTRIBUTIONS, defaults["attributions"])
    start_from_link("statuses", EVENT_STATUSES, defaults["statuses"])
    country_options = sorted(
        {code for codes in all_events["country_codes"] for code in codes if code},
        key=country_name,
    )
    start_from_link("countries", country_options, defaults["countries"])
    with st.sidebar:
        st.header(gettext("Filters"))
        reset_slot = st.container()
        period = st.selectbox(
            gettext("Period"),
            list(PERIODS),
            format_func=lambda key: str(PERIOD_LABELS[key]),
            key="period",
        )
        period_note = st.container()
        source_names = st.multiselect(
            gettext("Sources"),
            published,
            format_func=SHOWN_NAMES.__getitem__,
            key="sources",
        )
        domains = st.multiselect(
            gettext("Domain"),
            DOMAINS,
            format_func=lambda key: str(DOMAIN_LABELS[key]),
            on_change=select_domain_categories,
            key="domains",
        )
        categories = st.multiselect(
            gettext("Category"),
            category_options,
            format_func=lambda key: str(CATEGORY_LABELS[key]),
            key="categories",
        )
        actors = st.multiselect(
            gettext("Actor"),
            actor_options,
            format_func=country_name,
            placeholder=gettext("All events"),
            help=gettext(
                "A state that a source links to the event. Empty keeps every "
                "event, also those with no state named."
            ),
            key="actors",
        )
        attributions = st.multiselect(
            gettext("Attribution"),
            ATTRIBUTIONS,
            format_func=lambda key: str(ATTRIBUTION_LABELS[key]),
            help=gettext(
                "Who links the event to the actor. Every level is shown by default."
            ),
            key="attributions",
        )
        statuses = st.multiselect(
            gettext("Event status"),
            EVENT_STATUSES,
            format_func=lambda key: str(EVENT_STATUS_LABELS[key]),
            help=gettext(
                "Dismissed events (a source or an authority denies that the "
                "incident happened) are hidden by default."
            ),
            key="statuses",
        )
        countries = st.multiselect(
            gettext("Countries"),
            country_options,
            format_func=country_name,
            placeholder=gettext("All countries"),
            key="countries",
        )
    filters = Filters.of(
        days=PERIODS[period],
        sources=source_names,
        domains=domains,
        categories=categories,
        statuses=statuses,
        attributions=attributions,
        actors=actors,
        countries=countries,
    )
    values: dict[str, str | list[str]] = {
        "period": period,
        "sources": source_names,
        "domains": domains,
        "categories": categories,
        "actors": actors,
        "attributions": attributions,
        "statuses": statuses,
        "countries": countries,
    }
    query = share_query(values, defaults)
    show_in_address(query, list(values))
    unfiltered = is_unfiltered(query, view_state().page)
    with reset_slot:
        st.button(
            gettext("Reset filters"),
            key=RESET_KEY,
            on_click=reset_filters,
            icon=":material/filter_alt_off:",
            args=(published,),
            disabled=unfiltered,
        )
    return Selection(filters, countries, period_note, query, unfiltered)
