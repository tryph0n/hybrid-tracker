"""The section of the Russian Operations Against Europe Dataset (Leiden University)."""

from app.data_sections import Item, section_link
from app.source_texts.base import SourceText, code_url
from tracker.display.i18n import lazy_gettext
from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    CATEGORY_LABELS,
    EVENT_STATUS_LABELS,
    FIELD_LABELS,
)
from tracker.sources import DOCS_URL
from tracker.sources import leiden as adapter

CAVEAT = (
    "should be treated as speculative, likely to be incomplete (underreporting the "
    "total number of incidents) and subject to change"
)
"""The words of the author in the sheet `ReadMe`: a value, so no translation changes them."""


def text() -> SourceText:
    """Build the five parts of the section."""
    return SourceText(
        records=[
            Item(
                (),
                lazy_gettext(
                    "The dataset lists [Russian operations against "
                    "Europe](%(dataset)s) linked to the invasion of Ukraine in 2022: "
                    "sabotage, attacks and influence campaigns that take place in the "
                    "physical world or have a clear effect on it. Its author is Bart "
                    "Schuurman, a professor at Leiden University.",
                    dataset=adapter.DATASET_URL,
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "The author publishes versions of one [Excel "
                    "workbook](%(dataset)s) on Harvard Dataverse. The project reads "
                    "the sheet `EventData` of version %(version)s. A newer version "
                    "enters the data only after a review.",
                    dataset=adapter.DATASET_URL,
                    version=adapter.PINNED_VERSION,
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "The sheet `ReadMe` of the [workbook](%(dataset)s) gives the rules. "
                    "An incident is in the dataset for at least one of three reasons: "
                    "authorities or politicians linked it to Russia, it seems to fit a "
                    "pattern of similar incidents that officials suspected Russia of, "
                    "or journalists found hard evidence of a link to Russia. No column "
                    "says which reason applies. The same sheet defines the types of "
                    "incident.",
                    dataset=adapter.DATASET_URL,
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [turns each type into a category](%(code)s). "
                    '"Terrorism" becomes "%(bomb)s", "Vandalism" becomes '
                    '"%(vandalism)s", "Disruption" becomes "%(airspace)s", "Disruptive '
                    'immigration" becomes "%(migration)s" and "Unknown" becomes '
                    '"%(unclassified)s". The other types keep their name, and a plan or '
                    'an attempt gets the category of the act. The field "%(field)s" '
                    "keeps the type that the author gives.",
                    code=code_url(adapter),
                    bomb=CATEGORY_LABELS["bomb_or_threat"],
                    vandalism=CATEGORY_LABELS["symbolic_vandalism"],
                    airspace=CATEGORY_LABELS["airspace_disruption"],
                    migration=CATEGORY_LABELS["instrumentalised_migration"],
                    unclassified=CATEGORY_LABELS["unclassified"],
                    field=FIELD_LABELS["subcategory"],
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    'Each event gets the status "%(confirmed)s". Its state is Russia, '
                    'with the attribution "%(assessed)s" (see %(definitions)s), because '
                    "the dataset lists only incidents that the author links to Russia. "
                    "The second type that some incidents have, the goals, the targets "
                    "and the notes of the workbook are not in the data.",
                    confirmed=EVENT_STATUS_LABELS["confirmed"],
                    assessed=ATTRIBUTION_LABELS["assessed"],
                    definitions=section_link("definitions"),
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    "The author writes in the [workbook](%(dataset)s) that the data "
                    '"%(caveat)s". The dataset leaves out most cyber operations, the '
                    "intimidation of Russian opponents abroad, and spying with no clear "
                    "link to the invasion.",
                    dataset=adapter.DATASET_URL,
                    caveat=CAVEAT,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "It gives the month in which an incident starts, or only the year, "
                    "and a country or a sea as the place (see %(places)s). %(limits)s "
                    "covers the incidents that the author leaves out and the long "
                    "operations that fill several rows.",
                    places=section_link("places"),
                    limits=section_link("known-limits"),
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The incidents have no number in the workbook, so the "
                    "[id of an event](%(ids)s) comes from its year, month, title and "
                    "place. It changes when a new version edits one of them.",
                    ids=DOCS_URL + "data-dictionary.html#cluster-columns",
                ),
            ),
        ],
    )
