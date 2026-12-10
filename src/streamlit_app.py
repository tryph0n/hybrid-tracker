"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
This file is the entry point: it draws what every page shares (the navigation
and the filters), then runs the page that the visitor chose.
"""

import streamlit as st

from app import cache, language, navigation, sidebar
from app.state import view_state

st.set_page_config(page_title="Europe Hybrid Incidents Tracker", layout="wide")

loaded = cache.load()
view = view_state()
language.render()

page = st.navigation(navigation.pages(loaded))
view.page = page.url_path

selection = sidebar.render(loaded.events, loaded.published)
view.filters = selection.filters
view.countries = selection.countries
view.query = language.with_language(
    selection.query, view.language, language.PARAM in st.query_params
)
tables = cache.tables_of(loaded, selection.filters)
if tables.month_note:
    selection.period_note.caption(tables.month_note)

page.run()
