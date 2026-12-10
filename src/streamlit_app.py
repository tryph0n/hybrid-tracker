"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
"""

import streamlit as st

from app import cache, events, overview, sidebar, sources, where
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
    stop_text,
)
from tracker.sources import SOURCES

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
by_country = tables.shown.by_country

overview.render(tables.shown, tables.stops, filters, theme, stop_texts)
where.render_where(tables.shown, theme, countries)
where.render_countries(by_country, theme)

events.render(tables.shown)
sources.render(all_events, quality, listed_sources, context)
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
