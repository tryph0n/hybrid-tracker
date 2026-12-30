"""The charts on paper: each chart prints whole when the window is wider than the paper.

Streamlit 1.69.0 prints a Plotly chart at the width that it has on the screen. Its print
styles say that the drawing layers "have no viewBox, so a plot wider than the printed
column is cropped at the right edge rather than scaled" (issue #880). The charts of the
Overview page, for example, then lose their last months and the end of their bars.
"""

import streamlit as st

CHARTS = '[data-testid="stPlotlyChart"] .js-plotly-plot'
"""The charts of `st.plotly_chart`: the box of Streamlit and the root element of Plotly.

The points map is not in the list: its component has its own print (`points_map.js`).
"""

LAYERS = f"{CHARTS} .main-svg"
"""The drawing layers of the charts: the `svg` elements that Plotly makes at each draw."""

PRINT_SCRIPT = (
    """<script>(() => {
    if (window.printChartsDone) return;
    window.printChartsDone = true;
    const scaled = new Set();
    // A second event of the same print finds the layers scaled and changes nothing.
    addEventListener('beforeprint', () => {
        for (const layer of document.querySelectorAll('"""
    + LAYERS
    + """')) {
            const width = layer.getAttribute('width');
            const height = layer.getAttribute('height');
            if (layer.hasAttribute('viewBox') || !width || !height) continue;
            layer.setAttribute('viewBox', `0 0 ${width} ${height}`);
            scaled.add(layer);
        }
    });
    // Only the layers that this script scaled: a layer that had a viewBox keeps it.
    addEventListener('afterprint', () => {
        for (const layer of scaled) layer.removeAttribute('viewBox');
        scaled.clear();
    });
})()</script>"""
)
"""Gives each layer a `viewBox` of its own size while the page prints, so the browser
scales it to the column. It sets no style. Its text is fixed and it reads no data of the
app. It runs once for each load of the document, not again when the page runs again.

Limits: the text of a chart gets small when the window is wide, and an empty band stays
above and below, because the chart keeps its height. Streamlit says that its charts
"cannot re-render before the page prints", so a new drawing at the paper width is not
possible. The tables that are wider than the paper are not in the scope.
"""


def render() -> None:
    """Send the script to the browser: the entry point calls it once for all pages."""
    st.html(PRINT_SCRIPT, width="content", unsafe_allow_javascript=True)
