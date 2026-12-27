"""What the sections of the Data and method page share.

`page_data` draws the frame of the page and calls the module of each section, so a
section cannot import `page_data`: both import this module. It holds the headings,
the links from one section to another, the address of the record on the match rule,
and the rule that a text which names a source shows only when that source has
published rows.
"""

from collections.abc import Iterable
from dataclasses import dataclass

import streamlit as st

from tracker.display.i18n import LazyString, lazy_gettext
from tracker.display.pages import (
    ERROR_LABEL,
    INCLUSION_HEADING,
    PUBLISHED_DATASETS_HEADING,
)
from tracker.sources import DOCS_URL, SOURCES

SECTIONS = {
    "sources": lazy_gettext("Sources"),
    "period-covered-by-each-source": lazy_gettext("Period covered by each source"),
    "what-each-source-records": lazy_gettext("What each source records"),
    "freshness-of-each-source": lazy_gettext("Freshness of each source"),
    "definitions": lazy_gettext("Definitions"),
    "what-the-data-includes": INCLUSION_HEADING,
    "how-the-data-is-made": lazy_gettext("How the data is made"),
    "known-limits": lazy_gettext("Known limits"),
    "each-source": lazy_gettext("Each source"),
    "places": lazy_gettext("Places"),
    "sources-that-are-not-used": lazy_gettext("Sources that are not used"),
    "report-an-error": ERROR_LABEL,
    "published-datasets": PUBLISHED_DATASETS_HEADING,
}
"""The sections of the page in page order: the fixed anchor and the heading of each.

The anchor is the slug of the English heading, so the French page has the same
addresses as the English one. Each heading call of the page and the list of
links read this table.
"""

MATCH_RECORD_URL = DOCS_URL + "decisions/0004-deduplication.html"
"""The decision record of the rule that joins the rows of one incident."""


def section_header(anchor: str) -> None:
    """Draw the heading of a section of the page with its fixed anchor."""
    st.header(str(SECTIONS[anchor]), anchor=anchor)


def section_link(anchor: str) -> str:
    """The Markdown link to a section of the page, with its heading as the text."""
    return f"[{SECTIONS[anchor]}](#{anchor})"


@dataclass(frozen=True)
class Item:
    """One text with the sources that it names.

    Attributes:
        sources: The keys of `SOURCES` that the text names. It shows only when
            each of them has published rows.
        text: The message.
    """

    sources: tuple[str, ...]
    text: LazyString


def all_listed(sources: Iterable[str], listed_sources: Iterable[str]) -> bool:
    """Tell if every source of `sources` is in `listed_sources`.

    Args:
        sources: The keys of `SOURCES` that a text names.
        listed_sources: The sources of the Sources table, context sources
            included.

    Raises:
        ValueError: A key of `sources` is not in the registry. The page lists no
            source with that key, so the text would never show.
    """
    needed = set(sources)
    if unknown := needed - SOURCES.keys():
        raise ValueError(f"not a key of SOURCES: {', '.join(sorted(unknown))}")
    return needed <= set(listed_sources)


def shown(items: list[Item], listed_sources: list[str]) -> list[str]:
    """Return the texts of the items whose sources all have published rows.

    Args:
        items: The items, in order.
        listed_sources: The sources of the Sources table, context sources
            included.

    Returns:
        The texts in the language of the session.
    """
    return [
        str(item.text) for item in items if all_listed(item.sources, listed_sources)
    ]
