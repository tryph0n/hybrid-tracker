"""The sections under "Each source" on the Data and method page.

The registry gives the order, the title and the facts of each section, and
`source_texts` gives its paragraphs. No code here names a source. Two tables that
compare the sources come first (`source_shares`).
"""

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd
import streamlit as st

from app.blocks import TEXT_WIDTH
from app.data_sections import Item, all_listed, section_link, shown
from app.datasets import dataset_link
from app.source_shares import comparison_tables
from app.source_texts import REFERENCE_TEXTS, SOURCE_TEXTS
from app.source_texts.base import PageLink, SourceText
from tracker.display import formats
from tracker.display.i18n import gettext
from tracker.display.labels import SHOWN_NAMES, update_mode
from tracker.sources import (
    FAMILIES,
    REFERENCES,
    SOURCES,
    Reference,
    Source,
    family_sources,
)


@dataclass(frozen=True)
class Section:
    """One section, as the page draws it.

    Attributes:
        anchor: The registry key, so the address is the same in each language.
        heading: The name of the source or of the reference dataset.
        texts: The facts of the registry, then the paragraphs.
        page: The page to link under the texts, or None.
    """

    anchor: str
    heading: str
    texts: list[str]
    page: PageLink | None


def facts(entry: Source | Reference, update: str, families: tuple[str, ...]) -> str:
    """The lines on the homepage, the update mode, the licence and the datasets.

    Args:
        entry: The registry entry.
        update: The update mode, in the language of the session.
        families: The licence families of the published datasets to link. With none,
            the line on the datasets is left out.
    """
    lines = [
        formats.join(gettext("Homepage"), f"[{entry.homepage}]({entry.homepage})"),
        formats.join(gettext("Update"), update),
        formats.join(
            gettext("Licence"), f"[{gettext(entry.licence)}]({entry.licence_page})"
        ),
    ]
    if families:
        datasets = ", ".join(dataset_link(family) for family in families)
        lines.append(formats.join(gettext("Published in"), datasets))
    return "  \n".join(lines)


def paragraphs(text: SourceText, listed_sources: list[str]) -> list[str]:
    """One paragraph for each part of a section, with its name in bold.

    A part with no text to show is left out.

    Args:
        text: The parts of the section.
        listed_sources: The sources of the Sources table, context sources included.
    """
    parts: list[tuple[str, list[Item]]] = [
        (gettext("What it records"), text.records),
        (gettext("Files"), text.files),
        (gettext("How the source sets its values"), text.own_values),
        (gettext("What the project changes"), text.mapping),
        (gettext("Limits"), text.limits),
    ]
    return [
        f"**{name}.** {' '.join(texts)}"
        for name, items in parts
        if (texts := shown(items, listed_sources))
    ]


def sections(listed_sources: list[str]) -> list[Section]:
    """The sections in the order of the registry, the reference datasets last.

    A source has a section when it is listed. A reference dataset always has one,
    because the build of the data stops without it.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    found = []
    for key, source in SOURCES.items():
        if key in SOURCE_TEXTS and all_listed((key,), listed_sources):
            text = SOURCE_TEXTS[key]()
            families = tuple(f for f in FAMILIES if key in family_sources(f))
            head = facts(source, update_mode(source), families)
            body = paragraphs(text, listed_sources)
            found.append(Section(key, SHOWN_NAMES[key], [head, *body], text.page))
    for key, reference in REFERENCES.items():
        if key in REFERENCE_TEXTS:
            text = REFERENCE_TEXTS[key]()
            head = facts(reference, str(text.update), text.families)
            body = paragraphs(text, listed_sources)
            found.append(Section(key, reference.title, [head, *body], text.page))
    return found


def sections_part(
    events: pd.DataFrame,
    listed_sources: list[str],
    page_of: Callable[[str], st.Page],
) -> None:
    """Draw what the part holds, the two tables, then each section under its own heading.

    Args:
        events: The prepared events.
        listed_sources: The sources of the Sources table, context sources included.
        page_of: Gives the page of an address path, for the page that a section links.
    """
    st.markdown(
        gettext(
            "Two tables compare the sources: how exact their dates are, and who "
            "attributes their events. Then each source has a section, which says "
            "what the source records, which files it gives, how it sets its values, "
            "what the project changes and what the limits are. "
            "The sources are in the order of the table %(sources)s. The reference "
            "datasets come last: the project reads them to complete the data of the "
            "sources.",
            sources=section_link("sources"),
        ),
        width=TEXT_WIDTH,
    )
    comparison_tables(events, listed_sources)
    for section in sections(listed_sources):
        st.subheader(section.heading, anchor=section.anchor)
        for text in section.texts:
            st.markdown(text, width=TEXT_WIDTH)
        if section.page:
            st.page_link(page_of(section.page.path), icon=section.page.icon)
