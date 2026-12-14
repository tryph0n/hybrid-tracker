"""The credit entries of the Credits page, read from the registry.

This module has no Streamlit code: the page draws the entries, and a test reads
them with no page.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from tracker.display.i18n import gettext
from tracker.display.views import shown_name
from tracker.sources import Reference, Source


@dataclass(frozen=True)
class Credit:
    """What the Credits page says about one dataset.

    Attributes:
        title: The name that the page shows. A source has its shown name, a
            reference dataset its title.
        homepage: The home page of the dataset.
        licence: The licence, in the language of the session.
        licence_url: The page of the licence text, None when the registry
            gives none.
        citation: The credit text that the dataset asks for, as the registry
            writes it.
    """

    title: str
    homepage: str
    licence: str
    licence_url: str | None
    citation: str


def credits_of(
    listed_sources: list[str],
    sources: Mapping[str, Source],
    references: Mapping[str, Reference],
) -> list[Credit]:
    """Return one entry for each listed source, then one for each reference dataset.

    Args:
        listed_sources: The keys of the sources that the app lists. A source of
            `sources` that is not in this list has no entry.
        sources: The source registry.
        references: The reference datasets of the registry.

    Returns:
        The entries, the sources in the order of `listed_sources`.
    """
    entries = [
        Credit(
            title=shown_name(source.short_name, source.title),
            homepage=source.homepage,
            licence=gettext(source.licence),
            licence_url=None,
            citation=source.citation,
        )
        for name in listed_sources
        for source in [sources[name]]
    ]
    entries += [
        Credit(
            title=reference.title,
            homepage=reference.homepage,
            licence=gettext(reference.licence),
            licence_url=reference.licence_url,
            citation=reference.citation,
        )
        for reference in references.values()
    ]
    return entries
