"""The section of the threat-actor list of the MISP galaxy, a reference dataset."""

from app.data_sections import Item
from app.source_texts.base import ReferenceText, code_url
from tracker.display.i18n import lazy_gettext
from tracker.display.labels import FIELD_LABELS
from tracker.reference import actors as adapter
from tracker.sources import DOCS_URL, FAMILIES

REPOSITORY = "https://github.com/MISP/misp-galaxy/blob"
LIST_URL = f"{REPOSITORY}/{adapter.COMMIT}/clusters/{adapter.FILE_NAME}"
RULES_URL = f"{REPOSITORY}/main/CONTRIBUTE.md"
TABLE_URL = DOCS_URL + "data-dictionary.html#threat-actors"

DESCRIPTION = (
    "Known or estimated adversary groups targeting organizations and employees."
)
"""The words of the list on itself: a value, so no translation changes them."""


def text() -> ReferenceText:
    """Build the five parts of the section, and how the project refreshes the list."""
    return ReferenceText(
        update=lazy_gettext(
            "[By hand](%(steps)s), with a change of the code",
            steps=DOCS_URL + "add-a-source.html#take-newer-threat-groups",
        ),
        families=tuple(FAMILIES),
        records=[
            Item(
                (),
                lazy_gettext(
                    "The MISP galaxy is a set of public lists on cyber threats, made "
                    "for [MISP](%(misp)s), an open-source platform to share "
                    "threat information. The project reads the list of [threat "
                    'actors](%(actors)s): "%(description)s" It gives the other names '
                    "of a group and, for some groups, a country. It records no "
                    "incidents.",
                    misp="https://www.misp-project.org/",
                    actors="https://www.misp-galaxy.org/threat-actor/",
                    description=DESCRIPTION,
                ),
            ),
        ],
        files=[
            Item(
                (),
                lazy_gettext(
                    "The list is one JSON file on GitHub, which can change at any time. "
                    "The project reads the file `%(file)s` of [one "
                    "commit](%(url)s), `%(commit)s`, and rejects a download with "
                    "another SHA-256 digest.",
                    file=adapter.FILE_NAME,
                    url=LIST_URL,
                    commit=adapter.COMMIT[:7],
                ),
            ),
        ],
        own_values=[
            Item(
                (),
                lazy_gettext(
                    "The list is edited by hand, and anyone can propose a change. Its "
                    "[rules](%(rules)s) recommend the original source as the reference "
                    "of a group. They describe the country as the origin of the group "
                    "and define a level of confidence for it, which most groups of the "
                    "list do not have. The suspected state sponsor comes from the site "
                    "of the Council on Foreign Relations, cfr.org.",
                    rules=RULES_URL,
                ),
            ),
        ],
        mapping=[
            Item(
                (),
                lazy_gettext(
                    "The project [keeps](%(code)s) the names, the country and the "
                    "suspected state sponsor of each group, without the level of "
                    "confidence. When the list has no country for a group, the project "
                    "can add one from a public page. The table "
                    "[`threat_actors`](%(table)s) then names the page and quotes it.",
                    code=code_url(adapter),
                    table=TABLE_URL,
                ),
            ),
            Item(
                (),
                lazy_gettext(
                    "When a source attributes an incident to a group of this table, "
                    'the field "%(group)s" of the event gets the main name of the '
                    "group. A name that is not in the table is left out, because it "
                    "can be the name of a person. So is a name that two groups share.",
                    group=FIELD_LABELS["actor_name"],
                ),
            ),
        ],
        limits=[
            Item(
                (),
                lazy_gettext(
                    "The country is where the group is based. It is [not "
                    "proof](%(table)s) that this state sponsors the group, and the "
                    "project never takes the state or the attribution of an event from "
                    "it. A group that entered the list after the commit is not in the "
                    "data.",
                    table=TABLE_URL,
                ),
            ),
        ],
    )
