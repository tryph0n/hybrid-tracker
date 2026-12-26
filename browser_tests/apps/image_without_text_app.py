import plotly.graph_objects as go
import streamlit as st

st.title("An image with no text alternative")
st.plotly_chart(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])))
st.html(
    '<img width="8" height="8" '
    'src="data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==">'
)
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
