"""A chart of `st.plotly_chart` with the script of `src/app/print_charts.py`.

The last bar has its own colour, so a test can see on paper whether the chart is cut.
"""

import plotly.graph_objects as go
import streamlit as st
from print_charts_colours import FIRST, LAST

from app import print_charts

st.title("A chart to print")
print_charts.render()
figure = go.Figure(
    go.Bar(
        x=["a", "b", "c", "d"],
        y=[3, 5, 4, 6],
        marker_color=[FIRST, FIRST, FIRST, LAST],
    ),
    layout_height=300,
)
st.plotly_chart(figure)
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
