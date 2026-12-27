"""The texts of the sections under "Each source" on the Data and method page.

This module is the one home of these texts, by registry key. `data_sources` draws the
sections from it. To add a section, add its entry here: no code that draws the page
changes.
"""

from collections.abc import Callable
from dataclasses import dataclass

from app.data_sections import Item
from tracker.display.i18n import LazyString


@dataclass(frozen=True, kw_only=True)
class SourceText:
    """The five parts of the section of a source, in the order of the page.

    The items of a part make one paragraph. Each part has a link to a page where a
    reader can check it. An item that names another source holds the key of that
    source. The registry gives the title, the homepage, the update mode, the licence
    and the dataset, so no part repeats them.

    Attributes:
        records: What the source records and who publishes it.
        files: The files as the source serves them, how often it changes them and
            how the project fetches them.
        own_values: How the source sets its own values, for example its statuses.
        mapping: What the adapter changes: the fields that it reads and how it maps
            them.
        limits: What the source does not record, and the precision of its dates and
            places.
    """

    records: list[Item]
    files: list[Item]
    own_values: list[Item]
    mapping: list[Item]
    limits: list[Item]


@dataclass(frozen=True, kw_only=True)
class ReferenceText(SourceText):
    """The section of a reference dataset, with what its registry entry does not hold.

    Attributes:
        update: How the project refreshes the dataset. An entry of `REFERENCES` has no
            update mode.
        families: The licence families of the published datasets that hold its data,
            empty when none does.
    """

    update: LazyString
    families: tuple[str, ...]


SOURCE_TEXTS: dict[str, Callable[[], SourceText]] = {}
"""The text of each entry of `SOURCES`, by its key.

A function builds it at each call, because a link to a section of the page or a
number is written in the language of the session.
"""

REFERENCE_TEXTS: dict[str, Callable[[], ReferenceText]] = {}
"""The text of each entry of `REFERENCES`, by its key, built in the same way."""
