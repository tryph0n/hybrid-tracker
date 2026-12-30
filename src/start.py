"""Entry of the image: serves the dashboard and warms the process in the background.

Run from the repository root: streamlit run src/start.py
The dashboard alone still runs with: streamlit run src/streamlit_app.py
"""

import gc
import importlib
import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pyarrow as pa
import streamlit as st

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
    "plotly.io",
    "app.blocks",
    "app.cache",
    "app.data_limits",
    "app.data_method_limits",
    "app.data_places",
    "app.data_sections",
    "app.data_sources",
    "app.data_steps",
    "app.data_unused_sources",
    "app.datasets",
    "app.filter_query",
    "app.footer",
    "app.language",
    "app.navigation",
    "app.option_labels",
    "app.overview",
    "app.page_about",
    "app.page_actors",
    "app.page_countries",
    "app.page_controls",
    "app.page_credits",
    "app.page_data",
    "app.page_incidents",
    "app.page_map",
    "app.page_overview",
    "app.page_privacy",
    "app.points_map",
    "app.print_charts",
    "app.section_links",
    "app.sidebar",
    "app.source_records",
    "app.source_shares",
    "app.source_texts",
    "app.source_texts.base",
    "app.source_texts.cedb",
    "app.source_texts.eodi",
    "app.source_texts.eurepoc",
    "app.source_texts.euvsdisinfo",
    "app.source_texts.geonames",
    "app.source_texts.leiden",
    "app.source_texts.misp_galaxy",
    "app.source_texts.stanford",
    "app.state",
    "app.where",
    "streamlit.delta_generator",
    "tracker",
    "tracker.addresses",
    "tracker.clock",
    "tracker.method",
    "tracker.paths",
    "tracker.periods",
    "tracker.reference.actors",
    "tracker.reference.geonames",
    "tracker.schema",
    "tracker.sources",
    "tracker.sources.cedb",
    "tracker.sources.eodi",
    "tracker.sources.eurepoc",
    "tracker.sources.euvsdisinfo",
    "tracker.sources.leiden",
    "tracker.sources.stanford",
    "tracker.display.actors",
    "tracker.display.basemap",
    "tracker.display.charts",
    "tracker.display.chart_tables",
    "tracker.display.colours",
    "tracker.display.countries",
    "tracker.display.credits",
    "tracker.display.design",
    "tracker.display.formats",
    "tracker.display.gnss_coarse",
    "tracker.display.gnss_look",
    "tracker.display.gnss_style",
    "tracker.display.gnss_view",
    "tracker.display.hub",
    "tracker.display.i18n",
    "tracker.display.labels",
    "tracker.display.layers",
    "tracker.display.pages",
    "tracker.display.plotly_file",
    "tracker.display.privacy",
    "tracker.display.static_files",
    "tracker.display.steps",
    "tracker.display.texts",
    "tracker.display.unused_sources",
    "tracker.display.views",
)
"""Modules that the dashboard script imports, so the first session finds them loaded."""


def warm_up() -> None:
    """Import the dashboard modules and fill the caches of the default page.

    The read of the Hub comes first, then `app.warmup` fills the data, the tables,
    the split, the timeline, the counts of the states named and the domain chart
    of the Overview in each offered language, so the first session finds them.
    A failure is logged as a warning and stops nothing: the warm-up only saves
    time. A warm-up that ends runs one full collection, then freezes what the
    collector tracks, so the collection that Streamlit runs after each script
    run no longer walks the modules and the caches that the warm-up filled.
    Only this thread calls `gc.freeze()`, once, at the end of the warm-up.

    Limits:

    - After a new commit of the data, or after midnight UTC, the first session
      builds again what the cache keys hold with the commit and the day.
    - A frozen object in a reference cycle, such as a Plotly figure, stays in
      memory until the process ends, also when a cache drops it.
    - Streamlit logs `Thread 'warm-up': missing ScriptRunContext!`, because the
      thread has no session. The line is harmless.
    """
    started = time.monotonic()
    try:
        for name in DASHBOARD_MODULES:
            importlib.import_module(name)
        from app import warmup

        warmup.fill_default_page()
    except Exception:
        logger.warning(
            "Warm-up failed, the first session loads as before", exc_info=True
        )
        return
    gc.collect()
    gc.freeze()
    logger.info("Warm-up done in %.1f s", time.monotonic() - started)


@asynccontextmanager
async def lifespan(app: st.App) -> AsyncIterator[None]:
    """Log the Arrow memory pool, start the warm-up in a daemon thread, then serve.

    The image sets `ARROW_DEFAULT_MEMORY_POOL=system`. For a value that Arrow does
    not support it only logs a warning and keeps its default pool, so the backend
    in this line is what shows that the setting works.
    """
    logger.info("Arrow memory pool: %s", pa.default_memory_pool().backend_name)
    threading.Thread(target=warm_up, name="warm-up", daemon=True).start()
    yield


app = st.App("streamlit_app.py", lifespan=lifespan)
