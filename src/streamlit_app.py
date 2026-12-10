"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
"""

import streamlit as st

from app import cache, overview, sidebar, where
from app.blocks import chart_note
from tracker.clock import utc_today
from tracker.display import charts
from tracker.display.hub import (
    REPO_ID,
    UNREACHABLE,
    configured_revision,
)
from tracker.display.views import (
    footer_text,
    published_sources,
    sources_table,
    stop_text,
)
from tracker.schema import (
    PUBLISHED_COLUMNS,
)
from tracker.sources import SOURCES
from tracker.sources.base import ContextSource

st.set_page_config(page_title="Europe Hybrid Incidents Tracker", layout="wide")

theme = charts.theme_of(st.context.theme.type == "dark")

configured = configured_revision()
all_events, data_revision, data_date, hub_failure, quality, context = cache.load_events(
    configured
)
published = published_sources(all_events, list(SOURCES))
listed_sources = published_sources(all_events, list(SOURCES), context)

st.title("Europe Hybrid Incidents Tracker")
st.markdown(
    "Maps and charts of drone incidents, sabotage, cyber incidents and other "
    "events in Europe since 2022, as open and NonCommercial datasets record them. "
    "A reported incident is not a confirmed one, "
    "and a confirmed one is not an attribution. An attribution is a statement "
    "of the source named in each event, not an established fact: use the filters."
)


filters, countries, period_note = sidebar.render(all_events, published)
today = utc_today()
tables = cache.filtered_tables(
    all_events, data_revision, today, filters, list(published)
)
if tables.month_note:
    period_note.caption(tables.month_note)


stop_texts = [
    stop_text(stop, cache.SHOWN_NAMES[stop.source], SOURCES[stop.source].gap_reason)
    for stop in tables.stops
]
if tables.shown is None:
    st.info("No event matches these filters.")
    if stop_texts:
        chart_note("\n\n".join(stop_texts))
    st.stop()
lines, listed, by_country = (
    tables.shown.lines,
    tables.shown.listed,
    tables.shown.by_country,
)
link_sources = tables.shown.link_sources

overview.render(tables.shown, tables.stops, filters, theme, stop_texts)
where.render_where(tables.shown, theme, countries)
where.render_countries(by_country, theme)

st.divider()
st.subheader("Events")
st.caption(
    "One line for each incident. A value that the sources do not share is "
    "shown with the name of each source. The title, the dates and the place "
    "are those of the first source in the list of sources."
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
        "date": st.column_config.DateColumn("Date", format="YYYY-MM-DD"),
        "end_date": st.column_config.DateColumn("End date", format="YYYY-MM-DD"),
        "country_names": "Country",
        "domain_label": "Domain",
        "category_label": "Category",
        "title": st.column_config.TextColumn("What", width="large"),
        "status_label": "Status",
        "drone_presence_label": "Drone presence",
        "attribution_label": "Attribution",
        "actor_names": "Actors",
        "attributed_by_label": "Attributed by",
        **{
            f"link_{name}": st.column_config.LinkColumn(
                cache.SOURCE_NAMES[name], display_text="Open"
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
    "Download selection (CSV)",
    data=selection_csv,
    file_name="hybrid_incidents.csv",
    mime="text/csv",
    on_click="ignore",
)

st.divider()
st.subheader("Sources")
st.dataframe(
    sources_table(all_events, quality, listed_sources, context, SOURCES),
    # A missing value shows as a blank cell, not "None", and Events stays a
    # number column, so it sorts as numbers.
    placeholder="",
    hide_index=True,
    column_config={
        "Events": st.column_config.NumberColumn(
            "Events",
            help="Blank: the source holds no incidents (see the note below).",
        ),
        "Downloaded": st.column_config.TextColumn(
            "Downloaded",
            help="Time of the download whose data this table shows.",
        ),
        "Updated by source": st.column_config.TextColumn(
            "Updated by source",
            help=(
                "Date of the last change that the source gives. "
                "Blank: the source gives no date. The To column gives the "
                "newest day of its data."
            ),
        ),
        "Link": st.column_config.LinkColumn("Link"),
    },
)
context_notes = [
    f"{SOURCES[name].short_name} holds {adapter.holds}, no incidents: its "
    "Events cell is blank."
    for name in listed_sources
    if isinstance(adapter := SOURCES[name].adapter, ContextSource)
]
if context_notes:
    st.caption(" ".join(context_notes))
st.caption(
    " ".join(
        f"{SOURCES[name].citation} {SOURCES[name].licence}." for name in listed_sources
    )
)
footer, failed = footer_text(
    repo_id=REPO_ID,
    revision=data_revision,
    revision_date=data_date,
    configured=configured,
    hub_failure=hub_failure,
    unreachable=UNREACHABLE,
)
if failed:
    st.markdown(footer)
else:
    st.caption(footer)
