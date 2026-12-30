"""The section of the European Repository of Cyber Incidents (EuRepoC)."""

from app.data_sections import Item, section_link
from app.source_texts.base import SourceText, code_url
from tracker.display.i18n import lazy_gettext
from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    CATEGORY_LABELS,
    DOMAIN_LABELS,
    EVENT_STATUS_LABELS,
    FIELD_LABELS,
)
from tracker.schema import SCOPE_START
from tracker.sources import DOCS_URL
from tracker.sources import eurepoc as adapter

ABOUT_URL = "https://eurepoc.eu/about-us/"
METHOD_URL = "https://eurepoc.eu/methodology/"
CODEBOOK_URL = f"{adapter.RECORD_PAGE}/preview/eurepoc_codebook_1_2.pdf"
HANDBOOK_URL = f"{adapter.RECORD_PAGE}/preview/eurepoc_dataset_handbook_0_1.pdf"


def text() -> SourceText:
    """Build the five parts of the section."""
    return SourceText(
        records=[
            Item(
                (),
                lazy_gettext(
                    "The European Repository of Cyber Incidents (EuRepoC) lists "
                    "[cyber incidents worldwide](%(method)s) that are publicly known "
                    "and have a political side: the target is a state or political "
                    "body, the incident is linked to a state or to a political motive, "
                    "or it became a political subject. Since February 2023, it also "
                    "lists each known incident against critical infrastructure. A "
                    "[group of research institutes](%(about)s) runs it.",
                    method=METHOD_URL,
                    about=ABOUT_URL,
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "The project reads two CSV files of [version %(version)s on "
                    "Zenodo](%(record)s): one has a row for each incident, the other "
                    "the attributions, the public statements on who is responsible. "
                    "A newer version enters the data only after a review.",
                    version=adapter.PINNED_VERSION,
                    record=adapter.RECORD_PAGE,
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "EuRepoC describes each incident with the terms of its "
                    "[codebook](%(codebook)s). An incident can have several types: "
                    "disruption, data theft, hijacking (access to a system and "
                    "control of it) and ransomware, which always comes with another type. "
                    "EuRepoC [makes no attribution itself](%(handbook)s). It records "
                    "those that others made public and marks one as settled: the only "
                    "one, or the most widely shared.",
                    codebook=CODEBOOK_URL,
                    handbook=HANDBOOK_URL,
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [keeps the incidents](%(code)s) from %(year)s on, and a few "
                    "campaigns that began earlier and were still active in %(year)s, with "
                    "a target in Europe, or with an area in Europe that [a person of the "
                    "project](%(review)s) gave from the text of the source when the "
                    "dataset names no country. It leaves out an incident when each "
                    "attribution names a criminal, a terrorist, an individual hacker "
                    "or a hacker for hire with no state link.",
                    code=code_url(adapter),
                    review=DOCS_URL + "add-a-source.html#correct-the-data-by-hand",
                    year=SCOPE_START.year,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    'Each event is in the domain "%(cyber)s" and gets the first '
                    'category that applies: "%(disruption)s", then "%(theft)s", then '
                    '"%(intrusion)s" for a hijacking. An incident whose only type is '
                    '"Not available" gets "%(undetermined)s". The field "%(types)s" keeps all '
                    'the types. The status is always "%(confirmed)s".',
                    cyber=DOMAIN_LABELS["cyber"],
                    disruption=CATEGORY_LABELS["service_disruption"],
                    theft=CATEGORY_LABELS["data_theft_or_leak"],
                    intrusion=CATEGORY_LABELS["intrusion"],
                    undetermined=CATEGORY_LABELS["undetermined_cyber_event"],
                    types=FIELD_LABELS["subcategory"],
                    confirmed=EVENT_STATUS_LABELS["confirmed"],
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The project reads the settled attribution, or all the others "
                    "when none is settled or when the settled one names an actor "
                    "that the project leaves out, such as a criminal, and keeps the "
                    'strongest: "%(official)s", then "%(assessed)s", '
                    'then "%(claimed)s" (see %(definitions)s). For an authority, the '
                    'field "%(attributed_by)s" gives the office or the institution, '
                    'not the person. The field "%(group)s" holds a name only when the '
                    "project's [list of groups](%(groups)s) has it.",
                    official=ATTRIBUTION_LABELS["official"],
                    assessed=ATTRIBUTION_LABELS["assessed"],
                    claimed=ATTRIBUTION_LABELS["claimed"],
                    definitions=section_link("definitions"),
                    attributed_by=FIELD_LABELS["attributed_by"],
                    group=FIELD_LABELS["actor_name"],
                    groups=DOCS_URL + "data-dictionary.html#threat-actors",
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    "EuRepoC [leaves out](%(method)s) many attacks by criminals on "
                    "companies. When it does not know the day or the month of an "
                    "incident, it [writes the 1st of the month or 1 "
                    "January](%(handbook)s), with no mark. So the project shows only "
                    "the month of each incident dated the 1st, and only the year of "
                    "each one dated 1 January, except where it sets the date itself: "
                    "an incident with no start date takes the month of its end date, "
                    "and one incident takes the start that its title gives.",
                    method=METHOD_URL,
                    handbook=HANDBOOK_URL,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The place gives only the countries or the regions of the targets "
                    "in Europe, and for some incidents an area that [a person of the "
                    "project](%(review)s) read in the text of the source (see "
                    "%(places)s). %(limits)s gives the number of "
                    "incidents at each step of the selection.",
                    places=section_link("places"),
                    review=DOCS_URL + "add-a-source.html#correct-the-data-by-hand",
                    limits=section_link("known-limits"),
                ),
            ),
            Item(
                ("cedb",),
                lazy_gettext(
                    "For an incident that CEDB also records, see %(limits)s and "
                    "%(made)s.",
                    limits=section_link("known-limits"),
                    made=section_link("how-the-data-is-made"),
                ),
            ),
        ],
    )
