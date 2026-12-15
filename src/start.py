"""Entry of the image: serves the dashboard and warms the process in the background.

Run from the repository root: streamlit run src/start.py
The dashboard alone still runs with: streamlit run src/streamlit_app.py
"""

import importlib
import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import streamlit as st

from tracker.display.hub import configured_revision, load_published, snapshot_dir

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(handler)

DASHBOARD_MODULES = (
    "pandas",
    "plotly.express",
    "plotly.graph_objects",
    "app.blocks",
    "app.cache",
    "app.data_limits",
    "app.language",
    "app.navigation",
    "app.overview",
    "app.page_about",
    "app.page_actors",
    "app.page_countries",
    "app.page_controls",
    "app.page_credits",
    "app.page_data",
    "app.page_events",
    "app.page_map",
    "app.page_overview",
    "app.sidebar",
    "app.state",
    "app.where",
    "streamlit.delta_generator",
    "tracker.clock",
    "tracker.reference.population",
    "tracker.schema",
    "tracker.sources",
    "tracker.sources.base",
    "tracker.display.actors",
    "tracker.display.charts",
    "tracker.display.countries",
    "tracker.display.credits",
    "tracker.display.i18n",
    "tracker.display.labels",
    "tracker.display.texts",
    "tracker.display.views",
)
"""Modules that the dashboard script imports, so the first session finds them loaded."""


def warm_up() -> None:
    """Import the dashboard modules and download the published files.

    The Hub disk cache then serves the first session. A failure is logged as a
    warning and stops nothing: the warm-up only saves time.
    """
    started = time.monotonic()
    try:
        for name in DASHBOARD_MODULES:
            importlib.import_module(name)
        load_published(configured_revision(), snapshot_dir())
    except Exception:
        logger.warning(
            "Warm-up failed, the first session loads as before", exc_info=True
        )
        return
    logger.info("Warm-up done in %.1f s", time.monotonic() - started)


@asynccontextmanager
async def lifespan(app: st.App) -> AsyncIterator[None]:
    """Start the warm-up in a daemon thread and let the server start at once."""
    threading.Thread(target=warm_up, name="warm-up", daemon=True).start()
    yield


app = st.App("streamlit_app.py", lifespan=lifespan)
