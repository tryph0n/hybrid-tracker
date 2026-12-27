"""The section "Sources that are not used" of the Data and method page."""

import streamlit as st

from app.blocks import TEXT_WIDTH
from tracker.display.i18n import gettext
from tracker.display.unused_sources import (
    CHECKED_LABEL,
    SOURCE_GROUPS,
    docs_links,
    group_table,
)
from tracker.sources import DOCS_URL, REPOSITORY_URL

ISSUE_URL = REPOSITORY_URL + "/issues/96"
"""The issue of the permission requests."""


def introduction() -> list[str]:
    """The paragraphs above the lists, in the language of the page."""
    return [
        gettext(
            "The data holds nothing from these sources today: for some, the "
            "project waits for a permission, and it does not use the others. The two "
            "headings, "
            "the text under each heading, the names, the terms and the reasons are "
            "quotes from the [register of the sources](%(register)s), which is "
            "written in English. The register also gives the licence of the sources "
            'that the project does not use. "%(checked)s" is the day on which the '
            "project read the terms of a source or looked for its data.",
            register=DOCS_URL + "sources.html",
            checked=CHECKED_LABEL,
        ),
        gettext(
            "A source can be added after a written permission. [Issue #96](%(issue)s) "
            "tracks the requests. Its [first decision](%(decision)s) was to use only "
            "the sources that anyone can download and reuse. A [comment of the same "
            "day](%(reopening)s) opened the issue again, so that the project could ask "
            "for permissions.",
            issue=ISSUE_URL,
            decision=ISSUE_URL + "#issuecomment-7220215763",
            reopening=ISSUE_URL + "#issuecomment-7220332986",
        ),
    ]


def unused_sources_part() -> None:
    """Draw the introduction, then each group of the register with its table.

    The heading of a group is a quote, the same in each language, so the anchor that
    Streamlit makes from it is fixed.
    """
    for text in introduction():
        st.markdown(text, width=TEXT_WIDTH)
    for group in SOURCE_GROUPS:
        st.subheader(group.heading)
        st.markdown(docs_links(group.definition), width=TEXT_WIDTH)
        st.table(
            group_table(group),
            alt=gettext('Sources of the group "%(group)s"', group=group.heading),
            hide_index=True,
        )
