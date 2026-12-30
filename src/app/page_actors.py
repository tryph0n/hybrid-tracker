"""The Actors page: the incidents linked to each state, and the groups that the sources name."""

from collections.abc import Callable
from typing import Any

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import (
    DATA_ICON,
    chart_table,
    data_table,
    draw_link,
    filter_link,
    page_lines,
    session_theme,
    shown_or_message,
    state_rows,
    states_table,
)
from app.filter_query import ACTORS_KEY, ATTRIBUTION_KEY
from app.language import session_language
from app.state import page_view
from tracker.display import charts, formats, texts
from tracker.display.actors import (
    LEVELS,
    Counts,
    group_rows,
    no_state_place,
    sources_naming_groups,
)
from tracker.display.chart_tables import country_table, domain_table, timeline_table
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import ATTRIBUTION_LABELS, FIELD_LABELS
from tracker.display.pages import (
    DATA_PATH,
    DATA_TITLE,
    INCIDENTS_PATH,
    INCLUSION_HEADING,
)
from tracker.display.views import is_weekly, search_groups, split_timeline
from tracker.sources import REFERENCES, THREAT_GROUPS_REFERENCE

URL_PATH = "actors"
TITLE = lazy_gettext("Actors")
DESCRIPTION = lazy_gettext(
    "The incidents that the sources link to each state, split by who makes "
    "the link, with the timeline, the domains and the countries affected, "
    "then the groups that the sources name, with their aliases."
)

NONE_KEY = "actor_none"
"""The key of the expander of the incidents with no state named."""

GROUP_SEARCH_KEY = "actor_group_search"
"""The key of the field that searches the groups: not the search of the Incidents page."""

GALAXY_TEXT = REFERENCES[THREAT_GROUPS_REFERENCE].title.split(",")[0]
"""The first words of the title of the MISP galaxy reference, as the Credits give it."""

TOP_COUNTRIES = 10
"""The number of countries in the chart of the countries affected."""


def expander_key(code: str) -> str:
    """Return the session key of the expander of a state."""
    return f"actor_{code}"


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the table of the states, one expander for each and the groups.

    The table "States named by the sources" comes first: every state with the
    count of each level, and the row "No state named" at its place, the rows of
    the Overview table with no limit (`blocks.states_table`). The expanders
    follow it, and each state ends with a link to its incidents on the Incidents page.
    The expanders form one list, ranked by incidents: the states in the order of
    `cache.state_panels_of`, with "No state named" after the states that have more
    incidents than it. The first expander is open on load and the others are
    closed. An expander draws its charts only when it is open, because the page
    would otherwise draw every chart of every state on each run. The page ends with
    the block of the groups that the sources name (`groups_block`).

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the link to the Incidents page.
    """
    _, filters = page_view()
    theme = session_theme()
    key = cache.state_key(loaded, filters)
    st.title(gettext("Actors"))
    page_lines(loaded)
    shown = shown_or_message(cache.tables_at(loaded, key))
    if shown is None:
        return
    weekly = is_weekly(filters.days)
    panels = cache.state_panels_of(shown.rows, key)
    bins = charts.timeline_bins(shown.timeline["line_date"], weekly)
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
    st.header(gettext("States named by the sources"))
    states_table(state_rows(shown, key, None), len(shown.lines), theme)
    st.caption(
        gettext(
            "The column Origin of the group only counts the incidents in which "
            "every row that names the state names it only as the country of "
            "origin of the group. The rule is in the section %(section)s of the "
            "page %(page)s.",
            section=str(INCLUSION_HEADING),
            page=str(DATA_TITLE),
        )
    )
    st.page_link(page_of(DATA_PATH), label=str(DATA_TITLE), icon=DATA_ICON)
    place = no_state_place(panels, none.incidents)
    for index, (code, state, incidents) in enumerate(panels.itertuples(index=False)):
        if index == place:
            none_expander(
                none,
                place == 0,
                theme,
                weekly,
                loaded,
                shown.first_day,
                bins,
                page_of(INCIDENTS_PATH),
            )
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
                        state,
                        level,
                        theme,
                        weekly,
                        loaded.revision_date,
                        shown.first_day,
                        bins,
                    )
                state_link(state, page_of(INCIDENTS_PATH), code)
    if place == len(panels):
        none_expander(
            none,
            place == 0,
            theme,
            weekly,
            loaded,
            shown.first_day,
            bins,
            page_of(INCIDENTS_PATH),
        )
    groups_block(shown.rows, loaded)


def groups_block(rows: pd.DataFrame, loaded: cache.Loaded) -> None:
    """Draw the groups that the passing rows name: a caption, a search field and a table.

    The rows are joined with the table of the groups on each run and are not
    cached: the key of a cache would not tell a failed read of the table from a
    good one at the same commit.

    Args:
        rows: The passing rows, from `Shown.rows`.
        loaded: The published data: all the rows for the sources that name a
            group, and the table of the groups, None when it could not be read.
    """
    st.header(gettext("Groups named by the sources"))
    sentences = [
        gettext(
            "The country of a group is its country of origin, not proof that "
            "a state directs it."
        )
    ]
    sources = sources_naming_groups(loaded.events)
    if sources:
        sentences.append(
            gettext(
                "Sources that name groups: %(sources)s.", sources=", ".join(sources)
            )
        )
    st.caption(" ".join(sentences))
    if loaded.actors is None:
        st.caption(
            gettext(
                "The aliases and the countries of the groups could not be "
                "read, so the search covers the group names only."
            )
        )
    groups = group_rows(rows, loaded.actors, GALAXY_TEXT)
    if groups.empty:
        st.caption(gettext("No source names a group in the selection."))
        return
    text = st.text_input(gettext("Name or alias"), key=GROUP_SEARCH_KEY)
    found = search_groups(groups, text)
    if found.empty:
        st.info(gettext("No group matches this name or alias."))
        return
    config: dict[str, Any] = {
        "group": st.column_config.TextColumn(gettext("Group"), pinned=True),
        "aliases": st.column_config.ListColumn(gettext("Aliases")),
        "incidents": st.column_config.NumberColumn(
            gettext("Incidents"), format=formats.count_format()
        ),
        "sources": gettext("Sources that name the group"),
        "country": gettext("Country of origin"),
        "country_by": gettext("Country given by"),
        "words": gettext("Words of the publisher"),
    }
    order = [name for name in config if name in found.columns]
    data_table(
        found,
        alt=gettext("Groups named by the sources, with the incidents of each"),
        hide_index=True,
        column_config={name: config[name] for name in order},
        column_order=order,
    )


def none_expander(
    none: Counts,
    expanded: bool,
    theme: charts.Theme,
    weekly: bool,
    loaded: cache.Loaded,
    first_day: str,
    bins: tuple[pd.Timestamp, pd.Timestamp] | None,
    incidents_page: st.Page,
) -> None:
    """Draw the expander of the incidents with no state named, with its link and its note.

    Args:
        none: The incidents with no state, from `cache.no_state_named_of`.
        expanded: True when the expander is the first of the page, so it is open on load.
        theme: The theme of the charts.
        weekly: True for weekly bins in the timeline.
        loaded: The published data, for the date of the data.
        first_day: The first covered day, `Shown.first_day`.
        bins: The range of every timeline of the page, from `charts.timeline_bins`.
        incidents_page: The Incidents page.
    """
    box = st.expander(
        texts.no_state_named_label(none.incidents),
        expanded=expanded,
        key=NONE_KEY,
        on_change="rerun",
    )
    if box.open:
        with box:
            charts_of(
                none,
                theme,
                weekly,
                loaded.revision_date,
                first_day,
                NONE_KEY,
                bins,
                gettext("No state named"),
            )
            no_attribution_link(incidents_page)
            st.caption(
                gettext(
                    "The Incidents page filtered on no attribution also lists the "
                    "incidents that another row links to a state, so its count "
                    "can be higher than the count of No state named."
                )
            )


def level_row(
    rows: pd.DataFrame,
    key: cache.StateKey,
    code: str,
    state: str,
    level: str,
    theme: charts.Theme,
    weekly: bool,
    data_date: str,
    first_day: str,
    bins: tuple[pd.Timestamp, pd.Timestamp] | None,
) -> None:
    """Draw the charts of one state at one level, and who attributed it.

    Args:
        rows: The passing rows, from `Shown.rows`.
        key: The key of the filter state, from `cache.state_key`.
        code: The state, a two-letter code.
        state: The name of the state, for the names of the charts and of the table.
        level: One of `LEVELS`.
        theme: The theme of the charts.
        weekly: True for weekly bins in the timeline.
        data_date: The date of the data, `Loaded.revision_date`.
        first_day: The first covered day, `Shown.first_day`.
        bins: The range of every timeline of the page, from `charts.timeline_bins`.
    """
    found = cache.state_level_of(rows, key, code, level)
    st.markdown(f"**{ATTRIBUTION_LABELS[level]}**")
    if not found.counts.incidents:
        st.caption(gettext("No incident at this level"))
        return
    st.caption(texts.level_incidents(found.counts.incidents))
    group = gettext(
        "%(state)s, %(level)s", state=state, level=str(ATTRIBUTION_LABELS[level])
    )
    charts_of(
        found.counts,
        theme,
        weekly,
        data_date,
        first_day,
        f"{expander_key(code)}_{level}",
        bins,
        group,
    )
    if found.attributed_by:
        data_table(
            pd.DataFrame(
                {
                    "by": list(found.attributed_by),
                    "incidents": list(found.attributed_by.values()),
                }
            ),
            alt=formats.join(gettext("Who attributed the incidents"), group),
            hide_index=True,
            placeholder="",
            column_config={
                "by": str(FIELD_LABELS["attributed_by"]),
                "incidents": st.column_config.NumberColumn(
                    gettext("Incidents"), format=formats.count_format()
                ),
            },
        )


def charts_of(
    counts: Counts,
    theme: charts.Theme,
    weekly: bool,
    data_date: str,
    first_day: str,
    key: str,
    bins: tuple[pd.Timestamp, pd.Timestamp] | None,
    group: str,
) -> None:
    """Draw the timeline, the domain mix and the countries affected of one group.

    When every incident of the group leaves the bars, the note that says so
    stands in for the timeline and its table.

    Args:
        counts: The incidents of the group.
        key: The prefix of the keys of the charts: two groups can have equal charts.
        theme: The theme of the charts.
        weekly: True for weekly bins in the timeline.
        data_date: The date of the data, `Loaded.revision_date`.
        first_day: The first covered day, `Shown.first_day`.
        bins: The range of every timeline of the page, from `charts.timeline_bins`.
        group: The state and its level, or "No state named", for the names of the charts.
    """
    lang = session_language()
    timeline, left_out = split_timeline(counts.in_domain, weekly)
    st.caption(texts.timeline_title(weekly))
    if not timeline.empty:
        st.plotly_chart(
            cache.timeline_chart(
                timeline, theme, weekly, (), data_date, first_day, lang, bins
            ),
            alt=texts.timeline_alt(weekly, group),
            config=charts.chart_config(),
            key=f"{key}_timeline",
        )
    if note := texts.left_out_note(left_out, weekly):
        st.caption(note)
    st.caption(gettext("Incidents per domain"))
    st.plotly_chart(
        cache.domain_mix_chart(counts.in_domain, theme, lang),
        alt=texts.domain_mix_alt(group),
        config=charts.chart_config(),
        key=f"{key}_domains",
    )
    st.caption(gettext("Incidents per country affected"))
    if counts.by_country.empty:
        st.caption(texts.no_country_named())
    else:
        st.plotly_chart(
            cache.country_domain_chart(
                counts.by_country_domain, counts.by_country, theme, TOP_COUNTRIES, lang
            ),
            alt=formats.join(
                gettext("Bar chart of the incidents per country affected, by domain"),
                group,
            ),
            config=charts.chart_config(),
            key=f"{key}_countries",
        )
        st.caption(
            gettext(
                "The %(count)d countries with the most incidents. An incident in "
                "two countries or two domains counts in both.",
                count=TOP_COUNTRIES,
            )
        )
    if st.toggle(texts.tables_switch_label(group), key=f"{key}_tables"):
        tables_of(counts, timeline, theme, weekly, group)


def tables_of(
    counts: Counts,
    timeline: pd.DataFrame,
    theme: charts.Theme,
    weekly: bool,
    group: str,
) -> None:
    """Draw the tables of the charts of one group: the timeline, the domains and the countries.

    A group with no bar has no timeline table, and a group that names no country
    has no table of the countries.

    Args:
        counts: The incidents of the group.
        timeline: The memberships that the bars draw, from `split_timeline`.
        theme: The theme of the charts.
        weekly: True for weekly bins in the timeline.
        group: The state and its level, or "No state named", for the names of the tables.
    """
    domains = list(theme.colors)
    if not timeline.empty:
        chart_table(
            timeline_table(timeline, weekly, domains),
            texts.timeline_table_alt(weekly, group),
            f"{texts.timeline_title(weekly)}. {texts.timeline_table_note(weekly)}",
        )
    chart_table(
        domain_table(counts.in_domain, domains),
        texts.domain_table_alt(group),
        gettext("Incidents per domain"),
    )
    if not counts.by_country.empty:
        chart_table(
            country_table(
                counts.by_country_domain, counts.by_country, domains, TOP_COUNTRIES
            ),
            texts.country_table_alt(group),
            f"{gettext('Incidents per country affected')}. {texts.empty_cell_note()}",
        )


def state_link(state: str, incidents_page: st.Page, code: str) -> None:
    """Draw the link that opens the Incidents page on the incidents of one state.

    The Actor filter is that state alone, so the list holds the incidents that
    the expander counts: those with a passing row that names the state.

    Args:
        state: The name of the state, for the label.
        incidents_page: The Incidents page.
        code: The state, a two-letter code.
    """
    draw_link(
        filter_link(
            gettext("List the incidents of %(state)s", state=state),
            incidents_page,
            {ACTORS_KEY: [code]},
        )
    )


def no_attribution_link(incidents_page: st.Page) -> None:
    """Draw the link that opens the Incidents page on the incidents with no attribution.

    Args:
        incidents_page: The Incidents page.
    """
    draw_link(
        filter_link(
            gettext("List the incidents with no attribution"),
            incidents_page,
            {ATTRIBUTION_KEY: ["none"]},
        )
    )
