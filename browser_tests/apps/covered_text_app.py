import plotly.graph_objects as go
import streamlit as st

st.title("A page with texts under its buttons")
st.plotly_chart(
    go.Figure(
        go.Bar(x=[1, 2], y=[1, 2], name="An entry of a legend", showlegend=True),
        layout={
            "legend": {"x": 1, "xanchor": "right", "y": 1, "yref": "container"},
            "modebar_color": "rgba(0, 0, 0, 0.2)",
        },
    )
)
with st.container(gap=None):
    st.write("A text above a table that is not as wide as the text")
    st.dataframe({"Column": [1, 2]}, width=200)
with st.container(key="footer-links"):
    st.page_link("https://example.org", label="Source")
