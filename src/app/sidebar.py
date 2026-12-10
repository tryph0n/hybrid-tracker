"""The filters of the sidebar."""

from typing import NamedTuple

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from app.cache import SHOWN_NAMES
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

PERIODS = {
    "All time": None,
    "Last 12 months": 365,
    "Last 90 days": 90,
    "Last 30 days": 30,
}


class Selection(NamedTuple):
    """What the page reads from the sidebar."""

    filters: Filters
    countries: list[str]
    period_note: DeltaGenerator


def select_domain_categories() -> None:
    """Select every category of the chosen domains: runs when the Domain changes."""
    st.session_state["categories"] = [
        c for c in CATEGORIES if CATEGORY_DOMAINS[c] in st.session_state["domains"]
    ]


def render(all_events: pd.DataFrame, published: list[str]) -> Selection:
    """Draw the filters and return their values.

    Args:
        all_events: The prepared events: they give the options of the Actor and
            Countries filters.
        published: The sources that the data holds, in the source order.

    Returns:
        The state of the filters, the countries as picked, and the container of
        the Period note, which the page fills when it has the tables.
    """
    with st.sidebar:
        st.header("Filters")
        period_label = st.selectbox("Period", list(PERIODS), key="period")
        period_note = st.container()
        source_names = st.multiselect(
            "Sources",
            published,
            default=published,
            format_func=SHOWN_NAMES.__getitem__,
            key="sources",
        )
        domains = st.multiselect(
            "Domain",
            DOMAINS,
            default=DOMAINS,
            format_func=lambda key: DOMAIN_LABELS[key],
            on_change=select_domain_categories,
            key="domains",
        )
        category_options = [c for c in CATEGORIES if CATEGORY_DOMAINS[c] in domains]
        if "categories" not in st.session_state:
            st.session_state["categories"] = category_options
        categories = st.multiselect(
            "Category",
            category_options,
            format_func=lambda key: CATEGORY_LABELS[key],
            key="categories",
        )
        actor_options = sorted(
            {code for codes in all_events["actor_codes"] for code in codes},
            key=country_name,
        )
        actors = st.multiselect(
            "Actor",
            actor_options,
            format_func=country_name,
            placeholder="All events",
            help="A state that a source links to the event. Empty keeps every event, "
            "also those with no state named.",
            key="actors",
        )
        attributions = st.multiselect(
            "Attribution",
            ATTRIBUTIONS,
            default=ATTRIBUTIONS,
            format_func=lambda key: ATTRIBUTION_LABELS[key],
            help="Who links the event to the actor. Every level is shown by default.",
            key="attributions",
        )
        statuses = st.multiselect(
            "Event status",
            EVENT_STATUSES,
            default=["confirmed", "unconfirmed"],
            format_func=lambda key: EVENT_STATUS_LABELS[key],
            help=(
                "Dismissed events (a source or an authority denies that the "
                "incident happened) are hidden by default."
            ),
            key="statuses",
        )
        country_options = sorted(
            {code for codes in all_events["country_codes"] for code in codes if code},
            key=country_name,
        )
        countries = st.multiselect(
            "Countries",
            country_options,
            format_func=country_name,
            placeholder="All countries",
            key="countries",
        )
    filters = Filters.of(
        days=PERIODS[period_label],
        sources=source_names,
        domains=domains,
        categories=categories,
        statuses=statuses,
        attributions=attributions,
        actors=actors,
        countries=countries,
    )
    return Selection(filters, countries, period_note)
