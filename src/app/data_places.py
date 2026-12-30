"""The section "Places" of the Data and method page: how precisely each source places an event.

The other sections link it for the place of an event, so the levels of place, the
events with no country and the towns that no source gives are explained only here.
"""

import datetime
from collections.abc import Callable

import pandas as pd
import streamlit as st

from app.blocks import MAP_ICON, OVERVIEW_ICON, TEXT_WIDTH, count_table, small
from app.data_sections import Item, section_link, shown
from tracker.display import formats
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import DOMAIN_LABELS, FIELD_LABELS, PLACE_PRECISION_LABELS
from tracker.display.pages import (
    COORDINATE_SOURCES_HEADING,
    MAP_PATH,
    OVERVIEW_PATH,
    PLACE_TILES_HEADING,
)
from tracker.display.views import place_precision_table
from tracker.sources import DOCS_URL, REPOSITORY_URL

LATEST_CHECK = datetime.date(2026, 12, 28)
"""The latest date of the "Checked" columns of `docs/sources.md`. The image of the
app holds no docs, so the date is written here and a test compares it with the page."""

COLUMNS_URL = DOCS_URL + "data-dictionary.html#columns"
"""The part of the data dictionary that says what the place columns hold."""


def source_places(listed_sources: list[str]) -> list[str]:
    """What each source of incidents gives as the place, one text for each source.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    items = [
        Item(
            ("eodi",),
            lazy_gettext(
                "EODI gives the coordinates of an incident or, when it has none, the "
                "name of a place, a region of a country, or only the country. It "
                "records [drone incidents only](%(recorded)s), so all its events are "
                'in the domain "%(air)s".',
                recorded="https://droneobservatory.eu/en/methodology#que",
                air=DOMAIN_LABELS["air"],
            ),
        ),
        Item(
            ("leiden",),
            lazy_gettext(
                "Leiden gives one or more countries or seas, and no town or "
                "coordinates. When it names a sea and no country, the event counts in "
                "no country and is on no map."
            ),
        ),
        Item(
            ("eurepoc",),
            lazy_gettext(
                "For the targets in Europe, EuRepoC gives their countries or, when it "
                "names no country, only a region of several countries or an "
                "organisation of states, such as Western Europe or NATO."
            ),
        ),
        Item(
            ("cedb",),
            lazy_gettext(
                "CEDB gives the country of the target, or only the European Union. "
                "A target in Greenland counts in Denmark, and one in Gibraltar, the "
                "Isle of Man or Guernsey counts in the United Kingdom; the place "
                "keeps the name that the source gives."
            ),
        ),
        Item(
            ("eurepoc", "cedb"),
            lazy_gettext(
                "For some CEDB and EuRepoC rows that name no target country, a person "
                "of the project gave the area, or the state, from the text of the "
                "source: Europe, the Baltic states, the European Union or NATO, for "
                "example. The source wins as soon as it gives a target itself. A new "
                "row that gives no target country and no area in Europe stays out of "
                "the data until a person adds its place."
            ),
        ),
    ]
    return shown(items, listed_sources)


def region_text(listed_sources: list[str]) -> str:
    """The paragraph on what an event with only a region carries.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    items = [
        Item(
            (),
            lazy_gettext(
                "An event with only a region has [no coordinates](%(columns)s), "
                "because its source does not say where in the region the event took "
                "place.",
                columns=COLUMNS_URL,
            ),
        ),
        Item(
            ("eodi",),
            lazy_gettext(
                "EODI gives the country with the region, so the event counts in that "
                "country."
            ),
        ),
        Item(
            ("eurepoc", "cedb"),
            lazy_gettext(
                "When EuRepoC or CEDB gives only a region, the event has no country, "
                "so the event counts in no country and is on no map."
            ),
        ),
    ]
    return " ".join(shown(items, listed_sources))


def places(listed_sources: list[str]) -> list[str]:
    """The paragraphs of the section, in the order of the page.

    Args:
        listed_sources: The sources of the Sources table, context sources
            included. A sentence that names a source shows only when that source is
            in it.
    """
    return [
        gettext(
            "The sources place an event more or less precisely: by coordinates, by "
            "the name of a place such as a town, or only by a country, a sea or a "
            'region. The field "%(field)s" of an event [holds this level](%(columns)s).',
            field=FIELD_LABELS["geo_precision"],
            columns=COLUMNS_URL,
        ),
        "\n".join(f"- {text}" for text in source_places(listed_sources)),
        region_text(listed_sources),
        gettext(
            'For an event outside the domain "%(air)s", no source of incidents in use '
            "gives a town or coordinates as the place. A title can name a town, but "
            "the project does not take the place of an event from its title, because "
            "that would be an interpretation. The project [looks for the "
            "coordinates](%(rule)s) of a "
            "town only when the source records the town apart from the title.",
            air=DOMAIN_LABELS["air"],
            rule=REPOSITORY_URL + "/issues/46",
        ),
        gettext(
            "The project also checked other datasets of incidents and uses none of "
            "them: %(unused)s gives the reason for each. The [register of the "
            "sources](%(register)s) lists them with the other kinds of sources, and "
            "its latest check is of %(date)s. The register lists only the datasets "
            "that the project checked: others can exist.",
            unused=section_link("sources-that-are-not-used"),
            register=DOCS_URL + "sources.html",
            date=formats.day_month_year(LATEST_CHECK),
        ),
        gettext(
            "Two other pages show the places of the incidents that the filters "
            'select. On the Overview page, the part "%(tiles)s" counts the incidents '
            "with a point on the map, those with only a country and those with "
            'neither. On the Geography page, the part "%(coordinates)s" names the '
            "sources whose incidents have coordinates and those whose incidents "
            "have none.",
            tiles=PLACE_TILES_HEADING,
            coordinates=COORDINATE_SOURCES_HEADING,
        ),
    ]


def places_part(
    events: pd.DataFrame, listed_sources: list[str], page_of: Callable[[str], st.Page]
) -> None:
    """Draw the paragraphs, a link to each page that shows the places, then the table.

    Args:
        events: The prepared events.
        listed_sources: The sources of the Sources table, context sources included.
        page_of: Gives the page of an address path.
    """
    for text in places(listed_sources):
        st.markdown(text, width=TEXT_WIDTH)
    st.page_link(page_of(OVERVIEW_PATH), icon=OVERVIEW_ICON)
    st.page_link(page_of(MAP_PATH), icon=MAP_ICON)
    st.subheader(
        gettext("Number of events by place precision"),
        anchor="events-by-place-precision",
    )
    count_table(
        place_precision_table(events, listed_sources),
        gettext("Number of events of each source at each place precision"),
    )
    st.markdown(
        small(
            gettext(
                "A cell counts the events of the source in the published data by what "
                'the source gives as the place: "%(exact)s" means coordinates, '
                'which can be approximate, and "%(place)s" a name. Blank: the source has no '
                "event at that level. An "
                'event under "%(place)s" can still have a point on the map, with the '
                "[approximate coordinates](%(columns)s) of the town of that name in "
                "the GeoNames list. The event keeps its level, because its source "
                "gives only the name.",
                exact=PLACE_PRECISION_LABELS["exact"],
                place=PLACE_PRECISION_LABELS["place"],
                columns=COLUMNS_URL,
            )
        ),
        width=TEXT_WIDTH,
    )
