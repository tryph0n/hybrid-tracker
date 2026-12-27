import streamlit as st

st.title("A page with narrow tiles")
with st.container(width=160):
    st.metric("Short label", "12")
    st.page_link("https://example.org", label="Short link", width="stretch")
    st.metric(
        "A label with too many words",
        "12",
        delta="3",
        delta_description="the base period of the change",
    )
    st.page_link(
        "https://example.org", label="A link with too many words", width="stretch"
    )
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
