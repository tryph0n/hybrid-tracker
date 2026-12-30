"""The section of the Cyber Events Database (CEDB) of the University of Maryland."""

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
from tracker.sources import cedb as adapter

ABOUT_URL = f"{adapter.HOME_URL}/About"
METHOD_URL = f"{adapter.HOME_URL}/methodology"

DISRUPTIVE = "Impedes the target organization's normal operations"
EXPLOITIVE = "Illicitly access or exfiltrate sensitive information"
MIXED = "both disruptive and exploitative elements, such as a ransomware attack"
ATTRIBUTIONS = (
    "Attributions are taken directly from source material without independent "
    "validation."
)
"""The words of the methodology, like the three above: values, so no translation
changes them."""


def text() -> SourceText:
    """Build the five parts of the section."""
    return SourceText(
        records=[
            Item(
                (),
                lazy_gettext(
                    "The Cyber Events Database (CEDB) collects [public information on "
                    "cyber events](%(method)s) worldwide, from 2014 on. A cyber event "
                    "is the result of unauthorised technical actions that achieve an "
                    "effect on a target. The University of Maryland [maintains the "
                    "database](%(about)s).",
                    method=METHOD_URL,
                    about=ABOUT_URL,
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "The source publishes its records in one [Excel "
                    "workbook](%(page)s). Each month, a new workbook adds the events "
                    "of the month before. The project downloads the workbook every "
                    "day, so the corrections of the source also reach the data.",
                    page=adapter.PAGE_URL,
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "Scripts search websites and the news. [Researchers review the "
                    "results](%(method)s) and give each event a type: `Disruptive` "
                    '("%(disruptive)s"), `Exploitive` ("%(exploitive)s") or `Mixed` '
                    '("%(mixed)s"). They also give the actor a type, such as '
                    "`Nation-State`, `Hacktivist` (a person or group with a political or "
                    "social cause) or `Criminal`. The type of the event and the type "
                    "of the actor can also be `Undetermined`. On who is responsible, "
                    'the methodology says: "%(attributions)s"',
                    method=METHOD_URL,
                    disruptive=DISRUPTIVE,
                    exploitive=EXPLOITIVE,
                    mixed=MIXED,
                    attributions=ATTRIBUTIONS,
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [keeps a record](%(code)s) dated from %(year)s on "
                    "when its target is a European state or the European Union (or an area "
                    "that [a person of the project](%(review)s) gave from the text "
                    "of the source when the row names no country) and its "
                    "actor type is `Nation-State`, `Hacktivist` or `Undetermined`.",
                    code=code_url(adapter),
                    review=DOCS_URL + "add-a-source.html#correct-the-data-by-hand",
                    year=SCOPE_START.year,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    'Each event is in the domain "%(cyber)s", with the status '
                    '"%(confirmed)s". `Disruptive` and `Mixed` become the category '
                    '"%(disruption)s", `Exploitive` becomes "%(theft)s" and `Undetermined` '
                    'becomes "%(undetermined)s". The '
                    'field "%(subtype)s" keeps the more precise type of the source.',
                    cyber=DOMAIN_LABELS["cyber"],
                    confirmed=EVENT_STATUS_LABELS["confirmed"],
                    disruption=CATEGORY_LABELS["service_disruption"],
                    theft=CATEGORY_LABELS["data_theft_or_leak"],
                    undetermined=CATEGORY_LABELS["undetermined_cyber_event"],
                    subtype=FIELD_LABELS["subcategory"],
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "When a record gives the country of the actor, the event gets the "
                    'attribution "%(assessed)s" (see %(definitions)s), because the '
                    "source does not say who made the attribution. For the actor "
                    "types `Hacktivist` and `Undetermined`, the field "
                    '"%(attributed_by)s" says that this is the country of origin of '
                    'the group. Every other event has "%(none)s".',
                    assessed=ATTRIBUTION_LABELS["assessed"],
                    definitions=section_link("definitions"),
                    attributed_by=FIELD_LABELS["attributed_by"],
                    none=ATTRIBUTION_LABELS["none"],
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The description that the source writes can name the actor, who can "
                    "be a person. The project uses it as the title only when [a review "
                    "by hand](%(review)s) found that the actor field names no person. "
                    "The project builds every other title from the event type, the "
                    "industry (when the source gives it) and the place. The field "
                    '"%(group)s" holds a name only when the project\'s [list of '
                    "groups](%(groups)s) has it.",
                    review=DOCS_URL + "add-a-source.html#correct-the-data-by-hand",
                    group=FIELD_LABELS["actor_name"],
                    groups=DOCS_URL + "data-dictionary.html#threat-actors",
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    "The place is the country of the target or the European Union, "
                    "and for some rows with no country, an area that [a person of the "
                    "project](%(review)s) read in the text of the source (see "
                    "%(places)s). A date can be [an estimate of the "
                    "source](%(page)s), and no mark says so. The newest weeks are "
                    "missing, because each workbook ends with the month before.",
                    places=section_link("places"),
                    review=DOCS_URL + "add-a-source.html#correct-the-data-by-hand",
                    page=adapter.PAGE_URL,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "Since January 2025, the source [also searches a database of "
                    "world news](%(page)s) to find more events, so a rise in the "
                    "counts from that month on can come from this search. The source "
                    "estimates that 40 to 60 records of June 2025, worldwide, are missing "
                    "after an outage of that database.",
                    page=adapter.PAGE_URL,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "%(limits)s gives the counts at each step of the selection, and "
                    "says when one wave of attacks counts several times.",
                    limits=section_link("known-limits"),
                ),
            ),
            Item(
                ("eurepoc",),
                lazy_gettext(
                    "For an incident that EuRepoC also records, see %(limits)s and "
                    "%(made)s.",
                    limits=section_link("known-limits"),
                    made=section_link("how-the-data-is-made"),
                ),
            ),
        ],
    )
