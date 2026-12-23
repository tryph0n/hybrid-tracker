import streamlit as st

st.write("A page with no title")
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
