"""A page with the script of `src/app/print_charts.py` and no chart."""

import streamlit as st

from app import print_charts

st.title("A page with no chart")
print_charts.render()
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
