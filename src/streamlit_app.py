"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
This file is the entry point: it draws what every page shares (the navigation
and the filters), then runs the page that the visitor chose.
"""

import streamlit as st

from app import (
    cache,
    footer,
    language,
    navigation,
    print_charts,
    section_links,
    sidebar,
)
from app.state import view_state
from tracker.display.design import CONTENT_WIDTH
from tracker.display.labels import SHOWN_NAMES
from tracker.display.texts import month_note
from tracker.display.views import default_filters
from tracker.paths import STATIC_DIR

st.set_page_config(layout="wide", page_icon=STATIC_DIR / "favicon.svg")
# With the sidebar closed, the header shows `icon_image`: the wordmark is wider and
# pushed one entry of the menu into a "more" item at a width of 960 px.
st.logo(STATIC_DIR / "logo.svg", size="large", icon_image=STATIC_DIR / "favicon.svg")

view = view_state()
column = st.container(horizontal_alignment="center").container(
    width=CONTENT_WIDTH, key="page"
)
with column:
    # The script has no height: beside the switch, it adds no empty row to the page.
    with st.container(horizontal=True):
        language.render()
        section_links.render()
        print_charts.render()
    loaded = cache.load()

page = st.navigation(navigation.pages(loaded), position="top")
st.set_page_config(page_title=navigation.document_title(page))
view.page = page.url_path

selection = sidebar.render(
    loaded.events, loaded.published, uses_filters=navigation.uses_filters(view.page)
)
view.filters = selection.filters
view.countries = selection.countries
view.query = selection.query
view.values = selection.values
view.published = loaded.published
view.unfiltered = selection.unfiltered
view.default_filters = default_filters(loaded.published)
tables = cache.tables_of(loaded, selection.filters)
note = month_note(tables.month_sources, selection.filters.days, SHOWN_NAMES)
if note and navigation.uses_filters(view.page):
    selection.period_note.caption(note)

with column:
    page.run()
    footer.render(loaded, page.url_path)
