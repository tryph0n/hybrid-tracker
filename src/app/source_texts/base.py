"""The form of a section under "Each source", and what the modules of the texts share."""

from dataclasses import dataclass
from types import ModuleType

from app.data_sections import Item
from tracker.display.i18n import LazyString
from tracker.sources import REPOSITORY_URL


@dataclass(frozen=True, kw_only=True)
class PageLink:
    """The link from a section to a page of the app that shows the data of the source.

    It is not in a paragraph, because only a page link opens a page of the app in the
    same session. Its label is the title of the page.

    Attributes:
        path: The address path of the page.
        icon: The icon of the links to that page, a constant of `app.blocks`.
    """

    path: str
    icon: str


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
        page: The page to link under the five parts, or None.
    """

    records: list[Item]
    files: list[Item]
    own_values: list[Item]
    mapping: list[Item]
    limits: list[Item]
    page: PageLink | None = None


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


def code_url(module: ModuleType) -> str:
    """The address of the file of a module, for the link to the mapping of a source."""
    return f"{REPOSITORY_URL}/blob/main/src/{module.__name__.replace('.', '/')}.py"
