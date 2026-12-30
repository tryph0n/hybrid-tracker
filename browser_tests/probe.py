"""The page probe that the browser tests and `scripts/measure_load.py` both run.

The module imports nothing, so the script can load it by path. A change of the
Streamlit elements that the probe reads needs one fix here, and the browser tests
show it.
"""

CHART_SELECTOR = '[data-testid="stPlotlyChart"], [data-testid="stBidiComponentRegular"]'
"""The elements of Streamlit that hold a chart: its charts, and the points map.

The points map is the only component of the app. Streamlit makes its element, so the
probe also counts a map that its script did not draw.
"""

PROBE = (
    """() => {
    const app = document.querySelector('[data-testid="stApp"]');
    const charts = [...document.querySelectorAll('"""
    + CHART_SELECTOR
    + """')];
    return {
        state: app ? app.getAttribute('data-test-script-state') : null,
        background: app ? getComputedStyle(app).backgroundColor : null,
        containers: document.querySelectorAll('[data-testid="stElementContainer"]').length,
        loading: document.querySelectorAll('[data-testid="stSkeleton"]').length,
        exceptions: document.querySelectorAll('[data-testid="stException"]').length,
        titles: document.querySelectorAll('h1').length,
        footerLinks: document.querySelectorAll('.st-key-footer-links a').length,
        charts: charts.length,
        drawn: charts.filter((c) => c.querySelector('.js-plotly-plot .main-svg')).length,
    };
}"""
)
