"""The section of the GeoNames list of populated places, a reference dataset."""

from app.data_sections import Item, section_link
from app.source_texts.base import ReferenceText, code_url
from tracker.display.i18n import lazy_gettext
from tracker.reference import geonames as adapter
from tracker.sources import DOCS_URL

ABOUT_URL = "https://www.geonames.org/about.html"
README_URL = "https://download.geonames.org/export/dump/readme.txt"

CONTENT = "all cities with a population > 500 or seats of adm div down to PPLA4"
"""The words of the readme on the file: a value, so no translation changes them."""

NO_WARRANTY = (
    "without warranty or any representation of accuracy, timeliness or completeness"
)
"""The words of the readme on the whole database: a value, as `CONTENT`."""


def text() -> ReferenceText:
    """Build the five parts of the section, and how the project refreshes the file."""
    return ReferenceText(
        update=lazy_gettext(
            "[By hand](%(steps)s); a data run downloads the file only when the "
            "project has no copy of it",
            steps=DOCS_URL + "add-a-source.html#refresh-the-town-names",
        ),
        families=(),
        records=[
            Item(
                (),
                lazy_gettext(
                    "GeoNames is a [database of place names](%(about)s) of the whole "
                    "world, with the coordinates of each place. It records no "
                    "incidents. The project uses its list of towns to place an event "
                    "on the map when a source gives only the name of a town.",
                    about=ABOUT_URL,
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "The project reads the file `%(file)s`. The [readme](%(readme)s) "
                    'says that it holds "%(content)s": the towns of more than 500 '
                    "inhabitants, and smaller ones that are the seat of an "
                    "administrative division.",
                    file=adapter.FILE_NAME,
                    readme=README_URL,
                    content=CONTENT,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "GeoNames [exports its data every day](%(about)s), and the file has "
                    "no version number. So the project keeps each copy that it "
                    "downloads, with its date and its SHA-256 digest, and reads the "
                    "latest one.",
                    about=ABOUT_URL,
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "GeoNames [joins the data of many publishers](%(origin)s), such as "
                    "national mapping agencies and statistics offices, and its users "
                    "can [correct or add a place](%(manual)s). One "
                    "[code](%(codes)s) gives the type of each place, for example a "
                    "capital, a section of a town or an abandoned place.",
                    origin="https://www.geonames.org/datasources/",
                    manual="https://www.geonames.org/manual.html",
                    codes="https://www.geonames.org/export/codes.html",
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [leaves out](%(code)s) the sections of a town, the "
                    "abandoned, historical and destroyed places, and the former "
                    "capitals. It looks for the name in the country of the event, and "
                    "ignores case and accents. When several places have the name, the "
                    "project takes the first one in this order: the place whose main "
                    "name it is, then the one with the larger population, then a "
                    "capital, then the seat of a division (the largest division "
                    "first), then the one with the lower GeoNames number. Each "
                    "criterion decides only between places that are equal on the "
                    "criteria before it.",
                    code=code_url(adapter),
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "The event gets the coordinates of that place, and its column "
                    "`geo_precision` [says `place`](%(columns)s). Coordinates that a "
                    "source gives never change.",
                    columns=DOCS_URL + "data-dictionary.html#columns",
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    'GeoNames gives its data "%(no_warranty)s" ([readme](%(readme)s)). '
                    "It has one point for each town, which is not the site of the "
                    "event. An event gets no coordinates when the file does not have "
                    "its town, or has it only under another spelling. See also "
                    "%(limits)s and %(places)s.",
                    no_warranty=NO_WARRANTY,
                    readme=README_URL,
                    limits=section_link("known-limits"),
                    places=section_link("places"),
                ),
            ),
        ],
    )
