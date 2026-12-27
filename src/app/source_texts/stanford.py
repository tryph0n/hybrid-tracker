"""The section of the GNSS interference table of the Stanford GPS Lab."""

from app.blocks import MAP_ICON
from app.data_sections import Item, section_link
from app.source_texts.base import PageLink, SourceText, code_url
from tracker.display.i18n import lazy_gettext
from tracker.display.pages import MAP_PATH
from tracker.sources import DOCS_URL, REPOSITORY_URL
from tracker.sources import stanford as adapter

RESOURCES_URL = "https://rfi.stanford.edu/resources"
THESIS_URL = "https://doi.org/10.25740/xh654zt1756"
INTEGRITY_URL = "https://navi.ion.org/content/72/3/navi.716#sec-2"
TABLE_URL = DOCS_URL + "data-dictionary.html#gnss-interference"
ANSWERS_URL = f"{REPOSITORY_URL}/issues/50#issuecomment-7196536686"
LAYER_ISSUE_URL = f"{REPOSITORY_URL}/issues/80"
HOST_PLANS_URL = "https://render.com/pricing#compute"


def text() -> SourceText:
    """Build the five parts of the section, with the page that draws the table."""
    return SourceText(
        records=[
            Item(
                (),
                lazy_gettext(
                    "The Stanford GPS Lab [monitors GNSS interference](%(resources)s) "
                    "worldwide with ADS-B, the system in which aircraft broadcast "
                    "their position. GNSS is satellite navigation, such as GPS. For "
                    "each day and each cell of H3, a grid of hexagons that covers the "
                    "world, the source counts all the aircraft seen and those with low "
                    "navigation quality. These counts are not incidents: the project "
                    "keeps them in a table of their own, apart from the events.",
                    resources=RESOURCES_URL,
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "The project reads the [JSON file](%(resources)s) that the source "
                    "makes for each day, with the cells of the whole world. Each "
                    "refresh downloads the days that the project does not have yet. "
                    "It also downloads again the last %(days)s days that it has, "
                    "because the source [warned that recent results may be "
                    "incomplete](%(answers)s).",
                    resources=RESOURCES_URL,
                    days=adapter.RECHECK_DAYS,
                    answers=ANSWERS_URL,
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "With its position, an aircraft sends a Navigation Integrity "
                    "Category (NIC), a number for [the distance within which the "
                    "position is guaranteed](%(integrity)s). The higher the number, "
                    "the shorter the distance. In normal operation, the number is 7 "
                    "or more. The source counts an aircraft as one with low "
                    "navigation quality when it reports a NIC below 7, and [uses this "
                    "as an indicator](%(thesis)s) of possible interference.",
                    integrity=INTEGRITY_URL,
                    thesis=THESIS_URL,
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [keeps the cells](%(code)s) whose centre is in a box "
                    "around Europe and in which the source saw an aircraft. It does "
                    "not change the two counts, and it adds the share of "
                    "aircraft-hours with low navigation quality. The "
                    "[data dictionary](%(table)s) gives the limits of the box and "
                    "explains each column. The source "
                    "also publishes single events of interference, and files on "
                    "spoofing (false satellite signals). The project does not read "
                    "them.",
                    code=code_url(adapter),
                    table=TABLE_URL,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The GNSS layer of the Geography page reads one small file, which "
                    "each data run computes in advance, with the share of each cell "
                    "for each period that the filters offer: the share of "
                    "aircraft-hours with low navigation quality in the cell. The "
                    "table itself has one file for each month. The layer reads none "
                    "of them, because the free instance that runs the app has "
                    "[512 MB of memory](%(plans)s). The [issue on the "
                    "layer](%(issue)s) gives the peak of memory measured for a read "
                    "of two of these files.",
                    plans=HOST_PLANS_URL,
                    issue=LAYER_ISSUE_URL,
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    "A high share shows low navigation quality, not its cause: a NIC "
                    "below 7 [may reflect interference or a fault](%(thesis)s) in the "
                    "equipment of the aircraft. The table does not say where an "
                    "interference comes from or who is responsible for it.",
                    thesis=THESIS_URL,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The counts are [aircraft-hours](%(table)s): an aircraft seen in a "
                    "cell during 3 hours of a day counts 3 times. A cell with no "
                    "aircraft has no row, so no row means no data, not no "
                    "interference.",
                    table=TABLE_URL,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The table %(sources)s gives the first and the newest day, and the "
                    "measured counts of %(limits)s give the days with no row.",
                    sources=section_link("sources"),
                    limits=section_link("known-limits"),
                ),
            ),
        ],
        page=PageLink(path=MAP_PATH, icon=MAP_ICON),
    )
