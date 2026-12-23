import streamlit as st

st.title("A page that stops before its footer")
st.stop()
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
