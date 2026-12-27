import plotly.graph_objects as go
import streamlit as st

st.title("A whole page")
st.plotly_chart(go.Figure(go.Scatter(x=[1, 2], y=[1, 2]), layout_modebar_color="black"))
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
