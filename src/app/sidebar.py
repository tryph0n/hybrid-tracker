"""The filters of the sidebar."""

from typing import NamedTuple
from urllib.parse import parse_qs

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from app import option_labels, page_controls
from app.cache import SOURCE_NAMES
from app.filter_query import (
    ACTORS_KEY,
    ATTRIBUTION_KEY,
    CATEGORIES_KEY,
    COUNTRIES_KEY,
    DOMAINS_KEY,
    PERIOD_KEY,
    SOURCES_KEY,
    STATUSES_KEY,
    categories_of,
    filter_defaults,
    view_query,
)
from app.state import set_filters, use_link_token, view_state
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    CATEGORY_LABELS,
    DOMAIN_LABELS,
    EVENT_STATUS_LABELS,
    FIELD_LABELS,
    country_name,
    country_sort_key,
)
from tracker.display.views import Filters
from tracker.schema import ATTRIBUTIONS, DOMAINS, EVENT_STATUSES

PERIODS = {"all": None, "12m": 365, "90d": 90, "30d": 30}
"""The days of each period, by the code that the link carries."""

PERIOD_LABELS = {
    "all": lazy_gettext("All time"),
    "12m": lazy_gettext("Last 12 months"),
    "90d": lazy_gettext("Last 90 days"),
    "30d": lazy_gettext("Last 30 days"),
}

RESET_KEY = "reset_filters"


class Selection(NamedTuple):
    """What the page reads from the sidebar."""

    filters: Filters
    countries: list[str]
    period_note: DeltaGenerator
    query: str
    unfiltered: bool
    values: dict[str, str | list[str]]
    """The value of each filter by its key, as `share_query` reads them."""


def default_filters(published: list[str]) -> Filters:
    """Return the filters of the sidebar at their defaults.

    Args:
        published: The sources that the data holds, in the source order.
    """
    defaults = filter_defaults(published)
    return Filters.of(
        days=PERIODS[str(defaults[PERIOD_KEY])],
        sources=defaults[SOURCES_KEY],
        domains=defaults[DOMAINS_KEY],
        categories=defaults[CATEGORIES_KEY],
        statuses=defaults[STATUSES_KEY],
        attributions=defaults[ATTRIBUTION_KEY],
        actors=defaults[ACTORS_KEY],
        countries=defaults[COUNTRIES_KEY],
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


def start_from_link(
    key: str,
    options: list[str],
    default: str | list[str],
    *,
    from_address: bool = False,
) -> None:
    """Set the value of a filter from the address, once for each session or on a new token.

    The address carries the codes of the values, not their shown names, so a
    link keeps its meaning in any language.

    Args:
        key: The key of the filter, also its name in the address.
        options: The values that the filter accepts.
        default: The value of the filter when the address does not name it.
        from_address: True to set the value from the address also when the
            session has one: the run follows a link that changes filters.
    """
    if from_address or key not in st.session_state:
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


def select_domain_categories() -> None:
    """Select every category of the chosen domains: runs when the Domain changes."""
    st.session_state[CATEGORIES_KEY] = categories_of(st.session_state[DOMAINS_KEY])


def reset_filters(published: list[str]) -> None:
    """Set every filter and the controls of the pages back: runs when the button is clicked.

    The values are written, not deleted: a key that the session does not hold
    would start again from the address, which still holds the old values.

    Args:
        published: The sources that the data holds, in the source order.
    """
    set_filters(filter_defaults(published))
    page_controls.reset()


def render(
    all_events: pd.DataFrame, published: list[str], *, uses_filters: bool = True
) -> Selection:
    """Draw the filters and return their values.

    Args:
        all_events: The prepared events: they give the options of the Actor and
            Countries filters.
        published: The sources that the data holds, in the source order.
        uses_filters: Whether the page that runs reads the filters. When it
            does not, every filter and the reset button are drawn disabled,
            with a caption that says so. The values stay as they are.

    Returns:
        The state of the filters, the countries as picked, the container of
        the Period note, which the page fills when it has the tables, and the
        query string of the view.
    """
    defaults = filter_defaults(published)
    new = use_link_token()
    start_from_link(PERIOD_KEY, list(PERIODS), defaults[PERIOD_KEY], from_address=new)
    start_from_link(SOURCES_KEY, published, defaults[SOURCES_KEY], from_address=new)
    start_from_link(DOMAINS_KEY, DOMAINS, defaults[DOMAINS_KEY], from_address=new)
    category_options = categories_of(st.session_state[DOMAINS_KEY])
    defaults = filter_defaults(published, st.session_state[DOMAINS_KEY])
    start_from_link(
        CATEGORIES_KEY, category_options, defaults[CATEGORIES_KEY], from_address=new
    )
    actor_options = sorted(
        {code for codes in all_events["actor_codes"] for code in codes},
        key=country_sort_key,
    )
    start_from_link(ACTORS_KEY, actor_options, defaults[ACTORS_KEY], from_address=new)
    start_from_link(
        ATTRIBUTION_KEY, ATTRIBUTIONS, defaults[ATTRIBUTION_KEY], from_address=new
    )
    start_from_link(
        STATUSES_KEY, EVENT_STATUSES, defaults[STATUSES_KEY], from_address=new
    )
    country_options = sorted(
        {code for codes in all_events["country_codes"] for code in codes if code},
        key=country_sort_key,
    )
    start_from_link(
        COUNTRIES_KEY, country_options, defaults[COUNTRIES_KEY], from_address=new
    )
    with st.sidebar:
        st.header(gettext("Filters"))
        if not uses_filters:
            st.caption(gettext("This page does not use the filters"))
        reset_slot = st.container()
        period = option_labels.selectbox(
            gettext("Period"),
            list(PERIODS),
            format_func=lambda key: str(PERIOD_LABELS[key]),
            disabled=not uses_filters,
            key=PERIOD_KEY,
        )
        period_note = st.container()
        source_names = option_labels.multiselect(
            gettext("Sources"),
            published,
            format_func=SOURCE_NAMES.__getitem__,
            help=gettext(
                "The full names are in the column Short name of the Sources "
                "table on the Data and method page."
            ),
            disabled=not uses_filters,
            key=SOURCES_KEY,
        )
        domains = option_labels.multiselect(
            str(FIELD_LABELS["domain"]),
            DOMAINS,
            format_func=lambda key: str(DOMAIN_LABELS[key]),
            on_change=select_domain_categories,
            disabled=not uses_filters,
            key=DOMAINS_KEY,
        )
        categories = option_labels.multiselect(
            str(FIELD_LABELS["category"]),
            category_options,
            format_func=lambda key: str(CATEGORY_LABELS[key]),
            disabled=not uses_filters,
            key=CATEGORIES_KEY,
        )
        actors = option_labels.multiselect(
            gettext("Actor"),
            actor_options,
            format_func=country_name,
            placeholder=gettext("All events"),
            help=gettext(
                "A state that a source links to the event. Empty keeps every "
                "event, also those with no state named."
            ),
            disabled=not uses_filters,
            key=ACTORS_KEY,
        )
        attributions = option_labels.multiselect(
            str(FIELD_LABELS["attribution"]),
            ATTRIBUTIONS,
            format_func=lambda key: str(ATTRIBUTION_LABELS[key]),
            help=gettext(
                "Who links the event to the actor. Every level is shown by default."
            ),
            disabled=not uses_filters,
            key=ATTRIBUTION_KEY,
        )
        statuses = option_labels.multiselect(
            gettext("Event status"),
            EVENT_STATUSES,
            format_func=lambda key: str(EVENT_STATUS_LABELS[key]),
            help=gettext(
                "Dismissed events (a source or an authority denies that the "
                "incident happened) are hidden by default."
            ),
            disabled=not uses_filters,
            key=STATUSES_KEY,
        )
        countries = option_labels.multiselect(
            gettext("Countries"),
            country_options,
            format_func=country_name,
            placeholder=gettext("All countries"),
            disabled=not uses_filters,
            key=COUNTRIES_KEY,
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
        PERIOD_KEY: period,
        SOURCES_KEY: source_names,
        DOMAINS_KEY: domains,
        CATEGORIES_KEY: categories,
        ACTORS_KEY: actors,
        ATTRIBUTION_KEY: attributions,
        STATUSES_KEY: statuses,
        COUNTRIES_KEY: countries,
    }
    query = view_query(values, published)
    show_in_address(query, list(values))
    unfiltered = is_unfiltered(query, view_state().page)
    with reset_slot:
        st.button(
            gettext("Reset filters"),
            key=RESET_KEY,
            on_click=reset_filters,
            icon=":material/filter_alt_off:",
            args=(published,),
            disabled=unfiltered or not uses_filters,
        )
    return Selection(filters, countries, period_note, query, unfiltered, values)
