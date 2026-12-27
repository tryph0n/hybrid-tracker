"""The section of the cases of EUvsDisinfo."""

from app.data_sections import Item, section_link
from app.source_texts.base import SourceText, code_url
from tracker.display.i18n import lazy_gettext
from tracker.schema import SCOPE_START
from tracker.sources import DOCS_URL
from tracker.sources import euvsdisinfo as adapter

CASES_URL = "https://euvsdisinfo.eu/disinformation-cases/"
TABLE_URL = DOCS_URL + "data-dictionary.html#disinformation-cases"


def text() -> SourceText:
    """Build the five parts of the section."""
    return SourceText(
        records=[
            Item(
                (),
                lazy_gettext(
                    "The East StratCom Task Force of the European External Action "
                    "Service runs EUvsDisinfo. Each case in its [list](%(cases)s) is a "
                    "claim that EUvsDisinfo records as disinformation, not an incident. "
                    "So the cases are in a [table of their own](%(table)s), and no "
                    "count of incidents and no map of the app includes them.",
                    cases=CASES_URL,
                    table=TABLE_URL,
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "The project reads no file: it asks a server that EUvsDisinfo gives "
                    "access to with a key. Each day, it reads the new cases, and reads "
                    "again those of the %(days)s days before the newest one that it "
                    "has. Every %(interval)s or %(longest)s days, or [later when a "
                    "read fails](%(table)s), it reads all the cases from %(year)s on.",
                    days=adapter.HEAD_DAYS,
                    interval=adapter.FULL_INTERVAL.days,
                    # A run that starts a little earlier than the last one reaches
                    # the interval one day later.
                    longest=adapter.FULL_INTERVAL.days + 1,
                    table=TABLE_URL,
                    year=SCOPE_START.year,
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "EUvsDisinfo chooses the claims that it records. It gives each case "
                    "a date, a headline and the countries that the claim is about. The "
                    "project does not check these choices. A reader can look up a case "
                    "in the [list of EUvsDisinfo](%(cases)s): each row of the "
                    "project's table gives the address of the page of the case.",
                    cases=CASES_URL,
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [keeps](%(code)s) the identifier, the date, the "
                    "headline, the countries and the page address of each case from "
                    "%(year)s on. The date is the day in UTC. The countries become "
                    "two-letter codes: `Baltic states` gives three codes, and a part of "
                    "Georgia (`Georgian region of Abkhazia`) gives the code of "
                    "Georgia. Any other region (`EU`) and a former state (`USSR`) give "
                    "none, so a case that names only these has no country.",
                    code=code_url(adapter),
                    year=SCOPE_START.year,
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    "The headline sums up the claim: it is not a statement of fact. The "
                    "countries are not the place of an attack, and no column says who "
                    "made the claim. A case that EUvsDisinfo removes stays in the table "
                    "until [the next read of all the cases](%(table)s). A change to an "
                    "older case, which the daily read no longer covers, also waits for "
                    "that read. The number of cases for each month (see %(limits)s) "
                    "shows what EUvsDisinfo recorded, not how much disinformation "
                    "there was.",
                    table=TABLE_URL,
                    limits=section_link("known-limits"),
                ),
            ),
        ],
    )
