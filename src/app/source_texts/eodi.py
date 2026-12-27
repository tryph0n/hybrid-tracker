"""The section of the European Observatory of Drone Incidents (EODI)."""

from app.data_sections import MATCH_RECORD_URL, Item, section_link
from app.source_texts.base import SourceText, code_url
from tracker.display.i18n import lazy_gettext
from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    CATEGORY_LABELS,
    DOMAIN_LABELS,
    EVENT_STATUS_LABELS,
    FIELD_LABELS,
)
from tracker.display.views import SOURCES_LABELS
from tracker.sources import eodi as adapter

METHOD_URL = "https://droneobservatory.eu/en/methodology"


def text() -> SourceText:
    """Build the five parts of the section."""
    return SourceText(
        records=[
            Item(
                (),
                lazy_gettext(
                    "EODI records [drone incidents in Europe](%(scope)s): drones that "
                    "fly over a facility, enter an airspace from outside or disrupt an "
                    "airport. It finds them in the news and in [official "
                    "statements](%(origin)s). Its author, Lucas Alaniz Pintos, "
                    "publishes it [in a personal capacity](%(author)s).",
                    scope=METHOD_URL + "#que",
                    origin=METHOD_URL + "#fuentes",
                    author="https://droneobservatory.eu/en/independence",
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "EODI serves the incidents with coordinates in a CSV file, "
                    "[%(located)s](%(located_url)s), and the others in a JSON file, "
                    "[%(unlocated)s](%(unlocated_url)s). It [rebuilds the files every "
                    "hour](%(open_data)s). Each refresh of the project downloads both "
                    "in full and replaces all the events of EODI, so the data follows "
                    "its corrections.",
                    located=adapter.LOCATED_NAME,
                    located_url=adapter.LOCATED_URL,
                    unlocated=adapter.UNLOCATED_NAME,
                    unlocated_url=adapter.UNLOCATED_URL,
                    open_data=METHOD_URL + "#datos-abiertos",
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    'For EODI, "%(column)s" in the table %(sources)s is the newest '
                    "date of change of an incident in the two files. A change that "
                    "only removes incidents does not move it.",
                    column=SOURCES_LABELS["Updated by source"],
                    sources=section_link("sources"),
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "EODI gives each incident one of three [types](%(types)s): airport "
                    "disruption, which comes first when it applies; incursion, when it "
                    "is proven that the drone came from outside the country; "
                    "overflight, for any other flight over a facility or a town.",
                    types=METHOD_URL + "#tipos",
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The [status](%(statuses)s) says whether the incident happened. It "
                    'is "reported" when the news reports it, "confirmed" when an '
                    'authority states that it happened, "denied" when an authority '
                    'denies it, and "attributed" when an authority also says who is '
                    "responsible.",
                    statuses=METHOD_URL + "#estados",
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The [drone presence](%(presence)s) is another value: it says "
                    "whether an authority attributes the incident to a drone. The "
                    "statement of the authority is enough, without debris, images or "
                    "sensor data.",
                    presence=METHOD_URL + "#presencia",
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [translates the values of EODI](%(code)s). The three "
                    'types become the categories "%(disruption)s", "%(incursion)s" and '
                    '"%(overflight)s", all in the domain "%(air)s".',
                    code=code_url(adapter),
                    disruption=CATEGORY_LABELS["airport_disruption"],
                    incursion=CATEGORY_LABELS["airspace_incursion"],
                    overflight=CATEGORY_LABELS["drone_overflight"],
                    air=DOMAIN_LABELS["air"],
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    'The event status comes from the status: "confirmed" and '
                    '"attributed" become "%(confirmed)s", "reported" becomes '
                    '"%(unconfirmed)s" and "denied" becomes "%(dismissed)s" (see '
                    "%(definitions)s). The drone presence keeps its four values in a "
                    "field of its own, so a confirmed event can have a drone presence "
                    "that is not confirmed.",
                    confirmed=EVENT_STATUS_LABELS["confirmed"],
                    unconfirmed=EVENT_STATUS_LABELS["unconfirmed"],
                    dismissed=EVENT_STATUS_LABELS["dismissed"],
                    definitions=section_link("definitions"),
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "When EODI names a responsible state, the event takes that state "
                    'and the authority that named it, with the attribution "%(named)s".'
                    ' Every other event has "%(none)s".',
                    named=ATTRIBUTION_LABELS["official"],
                    none=ATTRIBUTION_LABELS["none"],
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "Titles and places are the English ones of EODI. The time of day "
                    "and the other fields of the files, for example the number of "
                    "drones, are not in the data. Each event links its page at EODI."
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    "EODI records [drones only](%(scope)s): no balloons, missiles or "
                    "crewed aircraft, and no authorised flights. The attacks of the "
                    "war in Ukraine are in [other files of EODI](%(open_data)s), which "
                    "the project does not read.",
                    scope=METHOD_URL + "#que",
                    open_data=METHOD_URL + "#datos-abiertos",
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    'Some dates are approximate: their "%(precision)s" is then '
                    "`approximate`. EODI places an incident as a [point with a "
                    "radius](%(scope)s), because the exact position is almost never "
                    "known. The data has the point and not the radius.",
                    precision=FIELD_LABELS["date_precision"],
                    scope=METHOD_URL + "#que",
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "%(limits)s says what happens to an event that EODI places by name "
                    "only, and to two events of EODI on one incident.",
                    limits=section_link("known-limits"),
                ),
            ),
            Item(
                ("leiden",),
                lazy_gettext(
                    "The match rule can never join a Leiden event and an event that "
                    "EODI places only in a country: neither gives a place that the "
                    "rule can compare. Only a [correction by hand](%(record)s) can "
                    "join them.",
                    record=MATCH_RECORD_URL + "#consequences",
                ),
            ),
        ],
    )
