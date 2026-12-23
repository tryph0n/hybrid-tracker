import plotly.graph_objects as go
import streamlit as st

DROP_DRAWING = """
const drop = () => document
    .querySelectorAll('.js-plotly-plot .main-svg')
    .forEach((node) => node.remove());
new MutationObserver(drop).observe(document.body, {childList: true, subtree: true});
drop();
"""

st.title("A chart element with no drawn chart")
st.html(f"<script>{DROP_DRAWING}</script>", unsafe_allow_javascript=True)
st.plotly_chart(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])))
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
