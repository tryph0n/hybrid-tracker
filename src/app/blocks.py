"""The blocks that the chart sections share."""

from typing import Any
from urllib.parse import parse_qs

import pandas as pd
import streamlit as st

from app import cache, language
from tracker.display.i18n import gettext
from tracker.display.texts import ChartNotes, stop_text
from tracker.display.views import Shown, SourceStop, Tables, WhereSplit
from tracker.sources import SOURCES

CHART_CONFIG = {"scrollZoom": False}
"""The Plotly config of each chart of the page."""

WHERE_KEY = "where"
"""The address parameter and the widget key of the filter by place of the Events page."""

OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"
"""The copyright page of OpenStreetMap, the same link in every language."""

OPENFREEMAP_URL = "https://openfreemap.org"
"""The site of the provider of the dark basemap."""

OPENMAPTILES_URL = "https://openmaptiles.org/"
"""The site of the schema and design of the dark basemap, as its licence asks."""


def link_params(
    query: str, language_code: str, in_address: bool
) -> dict[str, list[str]]:
    """Return the query parameters of a link from one page to another.

    A link opened in a new tab starts a session that takes the filters from the
    address only, so the link carries them. `lang` goes along only when the
    address of the view holds it, so that the filters and the language stay the
    same from page to page.

    Args:
        query: The query string of the filters, as `share_query` gives it.
        language_code: The language of the view.
        in_address: True when the address of the view holds `lang`.
    """
    params = parse_qs(query, keep_blank_values=True)
    if in_address:
        params[language.PARAM] = [language_code]
    return params


def part_links(
    split: WhereSplit, events_page: st.Page, params: dict[str, list[str]]
) -> None:
    """Draw the links that open the Events page on the incidents with no point.

    One link opens the incidents in a country only and one the incidents with no
    country, each with the filter of the place, and each only when its part has
    incidents, because a link to an empty list shows only a message. A label uses
    the words of the split line, so "at sea only" when every incident with no
    country is at sea.

    Args:
        split: The counts from `where_split`.
        events_page: The Events page.
        params: The query parameters of the link, as `link_params` gives them.
    """
    if split.countries_only:
        st.page_link(
            events_page,
            label=gettext("List the incidents in a country only on the Events page"),
            query_params={**params, WHERE_KEY: ["country"]},
        )
    if split.no_country:
        st.page_link(
            events_page,
            label=(
                gettext("List the incidents at sea only on the Events page")
                if split.at_sea
                else gettext("List the incidents with no country on the Events page")
            ),
            query_params={**params, WHERE_KEY: ["none"]},
        )


def map_credit(dark: bool) -> None:
    """Show the credit of the tiles of the map right under it.

    The credit control of the map folds after a pan, so this caption stays in view.
    The dark basemap is an OpenMapTiles style served by OpenFreeMap, so its caption
    names both with the OpenStreetMap credit.

    Args:
        dark: True when the map draws the dark basemap.
    """
    osm = f"[{gettext('© OpenStreetMap contributors')}]({OSM_COPYRIGHT_URL})"
    if dark:
        st.caption(
            f"[OpenFreeMap]({OPENFREEMAP_URL}) "
            f"[© OpenMapTiles]({OPENMAPTILES_URL}) {osm}"
        )
    else:
        st.caption(osm)


def chart_note(text: str) -> None:
    """Show the note of a chart as body text in a bordered block."""
    with st.container(border=True):
        st.markdown(text)


def chart_blocks(notes: ChartNotes) -> None:
    """Show the details of a chart, one block each, closed when the page loads."""
    for label, paragraphs in notes.blocks:
        with st.expander(label):
            for paragraph in paragraphs:
                st.markdown(paragraph)


def stop_texts(stops: list[SourceStop]) -> list[str]:
    """Return the text of each source that stops its data before the period."""
    return [
        stop_text(stop, cache.SHOWN_NAMES[stop.source], SOURCES[stop.source].gap_reason)
        for stop in stops
    ]


def shown_or_stop(tables: Tables) -> Shown:
    """Return the tables to draw, or tell that no event matches the filters and stop.

    The message and the notes of the stops come from here for every page that
    needs events, so the pages do not drift.

    Args:
        tables: The tables of the filter state, from `cache.tables_of`.
    """
    if tables.shown is not None:
        return tables.shown
    st.info(gettext("No event matches these filters."))
    if tables.stops:
        chart_note("\n\n".join(stop_texts(tables.stops)))
    st.stop()


def incident_table(
    lines: pd.DataFrame,
    link_sources: list[str],
    with_place: bool = False,
    **options: Any,
) -> Any:
    """Draw a table of incident lines, with the columns of the Events table.

    Args:
        lines: Incident lines, from `incident_lines`.
        link_sources: The sources that have a link column, from `Shown`.
        with_place: True to add the Place column after the Country column.
        **options: More arguments of `st.dataframe`, such as `key` or `on_select`.

    Returns:
        What `st.dataframe` returns.
    """
    return st.dataframe(
        lines[
            [
                "date",
                "end_date",
                "country_names",
                *(["place"] if with_place else []),
                "domain_label",
                "category_label",
                "title",
                "status_label",
                "drone_presence_label",
                "attribution_label",
                "actor_names",
                "attributed_by_label",
                *[f"link_{name}" for name in link_sources],
            ]
        ],
        hide_index=True,
        placeholder="",
        column_config={
            "date": st.column_config.DateColumn(gettext("Date"), format="YYYY-MM-DD"),
            "end_date": st.column_config.DateColumn(
                gettext("End date"), format="YYYY-MM-DD"
            ),
            "country_names": gettext("Country"),
            "place": gettext("Place"),
            "domain_label": gettext("Domain"),
            "category_label": gettext("Category"),
            "title": st.column_config.TextColumn(gettext("What"), width="large"),
            "status_label": gettext("Status"),
            "drone_presence_label": gettext("Drone presence"),
            "attribution_label": gettext("Attribution"),
            "actor_names": gettext("Actors"),
            "attributed_by_label": gettext("Attributed by"),
            **{
                f"link_{name}": st.column_config.LinkColumn(
                    cache.SOURCE_NAMES[name], display_text=gettext("Open")
                )
                for name in link_sources
            },
        },
        **options,
    )
