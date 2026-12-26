import streamlit as st

st.title("An image with no text alternative")
st.html(
    '<img width="8" height="8" '
    'src="data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==">'
)
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
