"""The Actors page: the incidents linked to each state, by attribution level."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from app import cache, language
from app.blocks import CHART_CONFIG, link_params, page_lines, shown_or_stop
from app.language import session_language
from app.state import ViewState, view_state
from tracker.display import charts, texts
from tracker.display.actors import LEVELS, Counts, no_state_place
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import ATTRIBUTION_LABELS
from tracker.display.views import is_weekly

URL_PATH = "actors"
TITLE = lazy_gettext("Actors")
DESCRIPTION = lazy_gettext(
    "The incidents that the sources link to each state, split by who makes "
    "the link, with the timeline, the domains and the countries affected."
)

NONE_KEY = "actor_none"
"""The key of the expander of the incidents with no state named."""

TOP_COUNTRIES = 10
"""The number of countries in the chart of the countries affected."""

EVENTS_PAGE = "events"
ATTRIBUTION_KEY = "attributions"
"""The key of the Attribution filter of the sidebar, also its name in the address."""

OPEN_EVENTS_FLAG = "actors_open_events"
"""The session flag that the click of the button sets, so the next run opens the Events page."""


def expander_key(code: str) -> str:
    """Return the session key of the expander of a state."""
    return f"actor_{code}"


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the number of incidents and one expander for each state and for no state.

    The expanders form one list, ranked by incidents: the states in the order of
    `cache.state_panels_of`, with "No state named" after the states that have more
    incidents than it. The first expander is open on load and the others are
    closed. An expander draws its charts only when it is open, because the page
    would otherwise draw every chart of every state on each run.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the button to the Events page.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    if st.session_state.pop(OPEN_EVENTS_FLAG, False):
        open_events_page(view, page_of)
    theme = charts.theme_of(st.context.theme.type == "dark")
    key = cache.state_key(loaded, view.filters)
    shown = shown_or_stop(cache.tables_at(loaded, key))
    weekly = is_weekly(view.filters.days)
    panels = cache.state_panels_of(shown.rows, key)
    bins = charts.timeline_bins(shown.rows["line_date"], weekly)

    st.title(gettext("Actors"))
    page_lines(loaded)
    st.markdown(texts.selection_size(len(shown.lines)))
    if len(panels) == 1:
        st.caption(
            gettext(
                "Only one state is named in the selection: %(state)s.",
                state=panels.iloc[0]["state"],
            )
        )
    st.caption(
        gettext(
            "Each count is the incidents that a source links to the state, "
            "under the level that this source gives. The counts follow the "
            "coverage of the sources. An incident can count in several states "
            "and under several levels, so the counts of the panels can add up "
            "to more than the incidents of the selection."
        )
    )

    none = cache.no_state_named_of(shown.rows, key)
    place = no_state_place(panels, none.incidents)
    for index, (code, state, incidents) in enumerate(panels.itertuples(index=False)):
        if index == place:
            none_expander(none, place == 0, theme, weekly, loaded, bins)
        position = index + 1 if index >= place else index
        box = st.expander(
            texts.state_incidents_label(state, incidents),
            expanded=position == 0,
            key=expander_key(code),
            on_change="rerun",
        )
        if box.open:
            with box:
                for level in LEVELS:
                    level_row(
                        shown.rows,
                        key,
                        code,
                        level,
                        theme,
                        weekly,
                        loaded.revision_date,
                        bins,
                    )
    if place == len(panels):
        none_expander(none, place == 0, theme, weekly, loaded, bins)


def none_expander(
    none: Counts,
    expanded: bool,
    theme: charts.Theme,
    weekly: bool,
    loaded: cache.Loaded,
    bins: tuple[pd.Timestamp, pd.Timestamp] | None,
) -> None:
    """Draw the expander of the incidents with no state named, with its button and its note.

    Args:
        none: The incidents with no state, from `cache.no_state_named_of`.
        expanded: True when the expander is the first of the page, so it is open on load.
        theme: The theme of the charts.
        weekly: True for weekly bins in the timeline.
        loaded: The published data, for the date of the data.
        bins: The range of every timeline of the page, from `charts.timeline_bins`.
    """
    box = st.expander(
        texts.no_state_named_label(none.incidents),
        expanded=expanded,
        key=NONE_KEY,
        on_change="rerun",
    )
    if box.open:
        with box:
            charts_of(none, theme, weekly, loaded.revision_date, NONE_KEY, bins)
            open_events_button()
            st.caption(
                gettext(
                    "The Events page filtered on no attribution also lists the "
                    "incidents that another row links to a state, so its count "
                    "can be higher than the count of No state named."
                )
            )


def level_row(
    rows: pd.DataFrame,
    key: cache.StateKey,
    code: str,
    level: str,
    theme: charts.Theme,
    weekly: bool,
    data_date: str,
    bins: tuple[pd.Timestamp, pd.Timestamp] | None,
) -> None:
    """Draw the charts of one state at one level, and who attributed it.

    Args:
        rows: The passing rows, from `Shown.rows`.
        key: The key of the filter state, from `cache.state_key`.
        code: The state, a two-letter code.
        level: One of `LEVELS`.
        theme: The theme of the charts.
        weekly: True for weekly bins in the timeline.
        data_date: The date of the data, `Loaded.revision_date`.
        bins: The range of every timeline of the page, from `charts.timeline_bins`.
    """
    found = cache.state_level_of(rows, key, code, level)
    st.markdown(f"**{ATTRIBUTION_LABELS[level]}**")
    if not found.counts.incidents:
        st.caption(gettext("No incident at this level"))
        return
    st.caption(texts.level_incidents(found.counts.incidents))
    charts_of(
        found.counts, theme, weekly, data_date, f"{expander_key(code)}_{level}", bins
    )
    if found.attributed_by:
        st.dataframe(
            pd.DataFrame(
                {
                    "by": list(found.attributed_by),
                    "incidents": list(found.attributed_by.values()),
                }
            ),
            hide_index=True,
            placeholder="",
            column_config={
                "by": gettext("Attributed by"),
                "incidents": st.column_config.NumberColumn(
                    gettext("Incidents"), format="%d"
                ),
            },
        )


def charts_of(
    counts: Counts,
    theme: charts.Theme,
    weekly: bool,
    data_date: str,
    key: str,
    bins: tuple[pd.Timestamp, pd.Timestamp] | None,
) -> None:
    """Draw the timeline, the domain mix and the countries affected of one group.

    Args:
        counts: The incidents of the group.
        key: The prefix of the keys of the charts: two groups can have equal charts.
        theme: The theme of the charts.
        weekly: True for weekly bins in the timeline.
        data_date: The date of the data, `Loaded.revision_date`.
        bins: The range of every timeline of the page, from `charts.timeline_bins`.
    """
    lang = session_language()
    st.caption(gettext("Events per week") if weekly else gettext("Events per month"))
    st.plotly_chart(
        cache.timeline_chart(
            counts.in_domain, theme, weekly, (), data_date, lang, bins
        ),
        config=CHART_CONFIG,
        key=f"{key}_timeline",
    )
    st.caption(gettext("Incidents per domain"))
    st.plotly_chart(
        cache.domain_mix_chart(counts.in_domain, theme, lang),
        config=CHART_CONFIG,
        key=f"{key}_domains",
    )
    st.caption(gettext("Incidents per country affected"))
    if counts.in_country.empty:
        st.caption(gettext("No country named."))
        return
    st.plotly_chart(
        cache.country_domain_chart(
            counts.in_country, counts.in_domain, theme, TOP_COUNTRIES, lang
        ),
        config=CHART_CONFIG,
        key=f"{key}_countries",
    )
    st.caption(
        gettext(
            "The %(count)d countries with the most incidents. An incident in "
            "two countries or two domains counts in both.",
            count=TOP_COUNTRIES,
        )
    )


def show_none_only() -> None:
    """Set the Attribution filter to no attribution only and ask for the Events page: runs on the click."""
    st.session_state[ATTRIBUTION_KEY] = ["none"]
    st.session_state[OPEN_EVENTS_FLAG] = True


def open_events_page(view: ViewState, page_of: Callable[[str], st.Page]) -> None:
    """Open the Events page on the incidents with no attribution.

    The address of an open session does not set a filter, so the click writes
    the filter into the session first, then the next run opens the page with
    the address that holds it. The switch does not wait for the button to be
    drawn again: the click changes the count in the label of the expander, and
    the browser then closes the expander and the button with it.

    Args:
        view: The view state of the session.
        page_of: Gives the page of an address path.
    """
    params = link_params(view.query, view.language, language.PARAM in st.query_params)
    params[ATTRIBUTION_KEY] = ["none"]
    st.switch_page(page_of(EVENTS_PAGE), query_params=params)


def open_events_button() -> None:
    """Draw the button that opens the Events page on the incidents with no attribution."""
    st.button(
        gettext("List the incidents with no attribution on the Events page"),
        on_click=show_none_only,
        icon=":material/list:",
    )
