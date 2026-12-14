"""The Events page: the table of incidents, its search box and the two CSV downloads."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import shown_or_stop
from app.state import view_state
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.views import cc_by_rows, search_incidents
from tracker.schema import PUBLISHED_COLUMNS
from tracker.sources import credit_lines, family_sources

URL_PATH = "events"
TITLE = lazy_gettext("Events")
SEARCH_KEY = "search"


def render(loaded: cache.Loaded) -> None:
    """Draw the title, the search box, the table of incidents and the downloads.

    The search text is in the address as `search`, and an empty box adds no
    parameter. The page writes it on each run, because a change of page clears
    the address of a parameter that no widget of the page is bound to. The page
    stops with a message when the filters or the search leave no incident.

    Args:
        loaded: The published data, from `cache.load`.
    """
    view = view_state()
    assert view.filters is not None, "the entry point draws the sidebar first"
    st.title(gettext("Events"))
    shown = shown_or_stop(cache.tables_of(loaded, view.filters))
    st.caption(
        gettext(
            "One line for each incident. A value that the sources do not share is "
            "shown with the name of each source. The title, the dates and the "
            "place are those of the first source in the list of sources."
        )
    )
    if SEARCH_KEY not in st.session_state:
        st.session_state[SEARCH_KEY] = st.query_params.get(SEARCH_KEY, "")
    text = st.text_input(
        gettext("Search"),
        key=SEARCH_KEY,
        placeholder=gettext("Search the title and the place"),
    )
    if text.strip():
        st.query_params[SEARCH_KEY] = text
    elif SEARCH_KEY in st.query_params:
        del st.query_params[SEARCH_KEY]
    found = search_incidents(shown.listed, text)
    lines = shown.lines[shown.lines["cluster_id"].isin(found)]
    listed = shown.listed[shown.listed["cluster_id"].isin(found)]
    if lines.empty:
        st.info(gettext("No event matches this search."))
        st.stop()
    link_sources = shown.link_sources
    st.dataframe(
        lines[
            [
                "date",
                "end_date",
                "country_names",
                "domain_label",
                "category_label",
                "title",
                "status_label",
                "drone_presence_label",
                "attribution_label",
                "actor_names",
                "attributed_by_label",
                *[f"link_{name}" for name in link_sources],
            ]
        ],
        hide_index=True,
        placeholder="",
        column_config={
            "date": st.column_config.DateColumn(gettext("Date"), format="YYYY-MM-DD"),
            "end_date": st.column_config.DateColumn(
                gettext("End date"), format="YYYY-MM-DD"
            ),
            "country_names": gettext("Country"),
            "domain_label": gettext("Domain"),
            "category_label": gettext("Category"),
            "title": st.column_config.TextColumn(gettext("What"), width="large"),
            "status_label": gettext("Status"),
            "drone_presence_label": gettext("Drone presence"),
            "attribution_label": gettext("Attribution"),
            "actor_names": gettext("Actors"),
            "attributed_by_label": gettext("Attributed by"),
            **{
                f"link_{name}": st.column_config.LinkColumn(
                    cache.SOURCE_NAMES[name], display_text=gettext("Open")
                )
                for name in link_sources
            },
        },
    )

    def csv_of(rows: pd.DataFrame) -> Callable[[], str]:
        """The builder of the CSV of `rows`, called when the reader clicks."""

        def build() -> str:
            return rows.assign(
                date=rows["date"].dt.strftime("%Y-%m-%d"),
                end_date=rows["end_date"].dt.strftime("%Y-%m-%d"),
            )[PUBLISHED_COLUMNS].to_csv(index=False)

        return build

    cc_by = cc_by_rows(listed, loaded.events, family_sources("open"))
    st.download_button(
        gettext("Download selection, CC BY (CSV)"),
        data=csv_of(cc_by),
        file_name="hybrid_incidents_cc_by.csv",
        mime="text/csv",
        on_click="ignore",
        key="download_cc_by",
        disabled=cc_by.empty,
    )
    if cc_by.empty:
        st.caption(gettext("No row of the selection comes from a CC BY source."))
    else:
        credits_of_file("open", cc_by)
    st.download_button(
        gettext("Download selection, CC BY-NC (CSV)"),
        data=csv_of(listed),
        file_name="hybrid_incidents_cc_by_nc.csv",
        mime="text/csv",
        on_click="ignore",
        key="download_cc_by_nc",
    )
    credits_of_file("nc", listed)


def credits_of_file(family: str, rows: pd.DataFrame) -> None:
    """Draw the credits of a file: each source that has a row in it, each reference.

    Args:
        family: The licence family of the file.
        rows: The rows of the file.
    """
    st.caption(
        gettext("Credits of this file:")
        + "\n"
        + "\n".join(credit_lines(family, set(rows["source"])))
    )
