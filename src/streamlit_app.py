"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
This file is the entry point: it draws what every page shares (the navigation
and the filters), then runs the page that the visitor chose.
"""

import streamlit as st

from app import cache, footer, language, navigation, sidebar
from app.state import view_state
from tracker.display.i18n import gettext
from tracker.display.texts import month_note

st.set_page_config(layout="wide")

view = view_state()
language.render()
st.set_page_config(page_title=gettext("Europe Hybrid Incidents Tracker"))
loaded = cache.load()

page = st.navigation(navigation.pages(loaded), position="top")
view.page = page.url_path

selection = sidebar.render(loaded.events, loaded.published)
view.filters = selection.filters
view.countries = selection.countries
view.query = selection.query
view.values = selection.values
view.published = loaded.published
view.unfiltered = selection.unfiltered
view.default_filters = sidebar.default_filters(loaded.published)
tables = cache.tables_of(loaded, selection.filters)
note = month_note(tables.month_sources, selection.filters.days, cache.SHOWN_NAMES)
view.month_note = note
if note:
    selection.period_note.caption(note)

page.run()
footer.render(loaded, page.url_path)
