"""The credit entries of the Credits page, read from the registry.

This module has no Streamlit code: the page draws the entries, and a test reads
them with no page.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from tracker.display.i18n import gettext
from tracker.sources import AppDataset, Reference, Source


@dataclass(frozen=True)
class Credit:
    """What the Credits page says about one dataset."""

    title: str
    """The name that the page shows. A source has its shown name, a reference dataset its title."""
    homepage: str
    """The home page of the dataset."""
    licence: str
    """The licence, in the language of the session."""
    licence_url: str | None
    """The page of the licence text, None when the registry gives none."""
    citation: str
    """The credit text that the dataset asks for, as the registry writes it."""


def credits_of(
    listed_sources: list[str],
    sources: Mapping[str, Source],
    shown_names: Mapping[str, str],
    references: Mapping[str, Reference],
    app_datasets: Mapping[str, AppDataset],
) -> list[Credit]:
    """Return one entry for each listed source, then reference dataset, then app dataset.

    Args:
        listed_sources: The keys of the sources that the app lists. A source of
            `sources` that is not in this list has no entry.
        sources: The source registry.
        shown_names: The shown name of each source.
        references: The reference datasets of the registry.
        app_datasets: The datasets that only the app reads.

    Returns:
        The entries, the sources in the order of `listed_sources`.
    """
    entries = [
        Credit(
            title=shown_names[name],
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
    entries += [
        Credit(
            title=dataset.title,
            homepage=dataset.homepage,
            licence=gettext(dataset.licence),
            licence_url=dataset.licence_url,
            citation=dataset.citation,
        )
        for dataset in app_datasets.values()
    ]
    return entries
