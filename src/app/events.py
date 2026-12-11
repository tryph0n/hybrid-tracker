"""The Events section of the page."""

import streamlit as st

from app import cache
from tracker.display.i18n import gettext
from tracker.display.views import Shown
from tracker.schema import PUBLISHED_COLUMNS


def render(shown: Shown) -> None:
    """Draw the Events section: the table of incidents and the CSV download.

    Args:
        shown: The tables of the filter state.
    """
    lines = shown.lines
    listed = shown.listed
    link_sources = shown.link_sources
    st.divider()
    st.subheader(gettext("Events"))
    st.caption(
        gettext(
            "One line for each incident. A value that the sources do not share is "
            "shown with the name of each source. The title, the dates and the "
            "place are those of the first source in the list of sources."
        )
    )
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

    def selection_csv() -> str:
        """The CSV of the selection of this run, built when the reader clicks."""
        return listed.assign(
            date=listed["date"].dt.strftime("%Y-%m-%d"),
            end_date=listed["end_date"].dt.strftime("%Y-%m-%d"),
        )[PUBLISHED_COLUMNS].to_csv(index=False)

    st.download_button(
        gettext("Download selection (CSV)"),
        data=selection_csv,
        file_name="hybrid_incidents.csv",
        mime="text/csv",
        on_click="ignore",
    )
