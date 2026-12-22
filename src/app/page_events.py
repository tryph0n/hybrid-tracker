"""The Events page: the incident table, its search, the detail panel and downloads."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import (
    EVENTS_PATH,
    WHERE_ALL,
    WHERE_KEY,
    incident_table,
    page_lines,
    show_filter_line,
    shown_or_message,
)
from app.page_controls import (
    KEPT_SEARCH_KEY,
    KEPT_WHERE_KEY,
    SEARCH_KEY,
    events_start,
)
from app.state import view_state
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.texts import as_written
from tracker.display.views import (
    WHERE_PARTS,
    Panel,
    cc_by_rows,
    incident_panel,
    member,
    search_incidents,
    where_part,
)
from tracker.schema import PUBLISHED_COLUMNS
from tracker.sources import credit_lines, family_sources

URL_PATH = EVENTS_PATH
TITLE = lazy_gettext("Events")
DESCRIPTION = lazy_gettext(
    "The table of incidents with a search, a detail panel for each incident and the CSV downloads."
)
TABLE_KEY = "events_table"


def events_columns(where: str) -> list[str]:
    """The columns that the Events table shows, in this order.

    Args:
        where: The code of the place filter.

    Returns:
        Six columns, and Place after Country unless the place filter is "all":
        the other columns stay in the data and in the column menu.
    """
    return [
        "date",
        "country_names",
        *([] if where == WHERE_ALL else ["place"]),
        "title",
        "status_label",
        "attribution_label",
        "attributed_by_label",
    ]


def render(loaded: cache.Loaded) -> None:
    """Draw the title, the search box, the table of incidents, the detail panel and the downloads.

    The search text is in the address as `search`, and an empty box adds no
    parameter. The place is there as `where`, with a code that is the same in
    every language (`all`, `located`, `country` or `none`), and "all" is written
    too. The page writes both on each run, because a change of page clears the
    address of a parameter that no widget of the page is bound to. A box and a
    filter with no value in the session (a new session, or a return from another
    page) take the address when it holds `where` or `search` (a missing one
    gives an empty search or "all"), else the values of the last visit. The page
    draws a message and returns when the filters, the search or the place leave no
    incident.

    Args:
        loaded: The published data, from `cache.load`.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    st.title(gettext("Events"))
    line = page_lines(loaded)
    shown = shown_or_message(cache.tables_of(loaded, view.filters))
    if shown is None:
        return
    st.caption(
        gettext(
            "One line for each incident. A value that the sources do not share is "
            "shown with the name of each source. The title, the dates and the "
            "place are those of the first source in the list of sources."
        )
    )
    if SEARCH_KEY not in st.session_state:
        start_values()
    text = st.text_input(
        gettext("Search"),
        key=SEARCH_KEY,
        placeholder=gettext("Search the title and the place"),
    )
    labels = where_labels()
    where = st.segmented_control(
        gettext("Place"),
        [WHERE_ALL, *WHERE_PARTS],
        format_func=labels.__getitem__,
        required=True,
        key=WHERE_KEY,
    )
    st.session_state[KEPT_SEARCH_KEY] = text
    st.session_state[KEPT_WHERE_KEY] = where
    assert where is not None, "the filter requires a choice"
    st.query_params[WHERE_KEY] = where
    if text.strip():
        st.query_params[SEARCH_KEY] = text
    elif SEARCH_KEY in st.query_params:
        del st.query_params[SEARCH_KEY]
    found = search_incidents(shown.listed, text)
    kept = member(shown.lines["cluster_id"], found)
    if where != WHERE_ALL:
        kept &= where_part(shown.lines) == where
    lines = shown.lines[kept]
    show_filter_line(line, loaded, len(lines))
    listed = shown.listed[member(shown.listed["cluster_id"], lines["cluster_id"])]
    if lines.empty:
        st.info(gettext("No event matches this search and this place."))
        return
    link_sources = shown.link_sources
    st.info(gettext("Choose a line of the table to see what each source records."))
    chosen = incident_table(
        lines,
        link_sources,
        with_place=True,
        column_order=events_columns(where),
        pin_date=True,
        key=TABLE_KEY,
        on_select="rerun",
        selection_mode="single-row",
    )

    panel = incident_panel(lines, listed, chosen.selection.rows)
    if panel is not None:
        draw_panel(panel)

    def csv_of(rows: pd.DataFrame) -> Callable[[], str]:
        """The builder of the CSV of `rows`, called when the reader clicks."""

        def build() -> str:
            return rows.assign(
                date=rows["date"].dt.strftime("%Y-%m-%d"),
                end_date=rows["end_date"].dt.strftime("%Y-%m-%d"),
            )[PUBLISHED_COLUMNS].to_csv(index=False)

        return build

    cc_by = cc_by_rows(listed, loaded.events, family_sources("open"))
    with st.container(horizontal=True):
        st.download_button(
            gettext("Download selection, CC BY (CSV)"),
            data=csv_of(cc_by),
            file_name="hybrid_incidents_cc_by.csv",
            mime="text/csv",
            on_click="ignore",
            key="download_cc_by",
            icon=":material/download:",
            disabled=cc_by.empty,
        )
        st.download_button(
            gettext("Download selection, CC BY-NC (CSV)"),
            data=csv_of(listed),
            file_name="hybrid_incidents_cc_by_nc.csv",
            mime="text/csv",
            on_click="ignore",
            key="download_cc_by_nc",
            icon=":material/download:",
        )
    if cc_by.empty:
        st.caption(gettext("No row of the selection comes from a CC BY source."))
    else:
        credits_of_file(gettext("Credits of the CC BY file:"), "open", cc_by)
    credits_of_file(gettext("Credits of the CC BY-NC file:"), "nc", listed)


def start_values() -> None:
    """Set the search and the place of a session that has no value for them."""
    st.session_state[SEARCH_KEY], st.session_state[WHERE_KEY] = events_start()


def where_labels() -> dict[str, str]:
    """The label of each choice of the filter by place, in the language of the session."""
    return {
        WHERE_ALL: gettext("All"),
        "located": gettext("At a place"),
        "country": gettext("In a country only"),
        "none": gettext("With no country"),
    }


def credits_of_file(heading: str, family: str, rows: pd.DataFrame) -> None:
    """Draw the credits of a file: each source that has a row in it, each reference.

    Args:
        heading: The line that names the file, such as "Credits of the CC BY file:".
        family: The licence family of the file.
        rows: The rows of the file.
    """
    st.caption(heading + "\n" + "\n".join(credit_lines(family, set(rows["source"]))))


def field_labels() -> dict[str, str]:
    """The label of each published column, in the language of the session."""
    return {
        "event_id": gettext("Event id"),
        "source": gettext("Source"),
        "date": gettext("Date"),
        "end_date": gettext("End date"),
        "date_precision": gettext("Date precision"),
        "countries": gettext("Country"),
        "place": gettext("Place"),
        "lat": gettext("Latitude"),
        "lon": gettext("Longitude"),
        "geo_precision": gettext("Place precision"),
        "domain": gettext("Domain"),
        "category": gettext("Category"),
        "subcategory": gettext("Subcategory"),
        "title": gettext("What"),
        "event_status": gettext("Status"),
        "drone_presence": gettext("Drone presence"),
        "actors": gettext("Actors"),
        "actor_name": gettext("Threat actor"),
        "attribution": gettext("Attribution"),
        "attributed_by": gettext("Attributed by"),
        "url": gettext("Link"),
        "cluster_id": gettext("Incident id"),
        "n_sources": gettext("Sources in this cluster"),
        "is_canonical": gettext("First source of the cluster"),
    }


def written(value: object) -> object:
    """A cell of the panel that Markdown shows as written: a text is escaped, a non-text is kept."""
    return as_written(value) if isinstance(value, str) else value


def draw_panel(panel: Panel) -> None:
    """Draw the panel of the chosen incident: the count, then one block for each row.

    Args:
        panel: The panel, from `incident_panel`.
    """
    st.header(gettext("Detail of the incident"))
    st.markdown(
        gettext(
            "Sources in this cluster: %(count)d (also counts the sources outside "
            "the filters)",
            count=panel.n_sources,
        )
    )
    labels = field_labels()
    for row, words in zip(panel.rows, panel.words, strict=True):
        shown = row | words | {"source": cache.SOURCE_NAMES[row["source"]]}
        with st.container(border=True):
            st.markdown(f"**{cache.SOURCE_NAMES[row['source']]}**")
            st.table(
                pd.DataFrame(
                    {
                        "field": [labels[column] for column in shown],
                        "value": [written(value) for value in shown.values()],
                    }
                ).set_index("field"),
                hide_header=True,
            )
            if row["url"]:
                st.link_button(
                    gettext("Open the source page"),
                    row["url"],
                    icon=":material/open_in_new:",
                )
    with st.expander(gettext("All fields")):
        st.table(
            pd.DataFrame(
                [
                    [written(row[column]) for row in panel.rows]
                    for column in PUBLISHED_COLUMNS
                ],
                index=[f"`{column}`" for column in PUBLISHED_COLUMNS],
                columns=[cache.SOURCE_NAMES[row["source"]] for row in panel.rows],
            )
        )
