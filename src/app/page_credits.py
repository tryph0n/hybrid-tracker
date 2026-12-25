"""The Credits page: who makes each dataset, where it comes from and how to credit it."""

import streamlit as st

from app import cache
from app.blocks import TEXT_WIDTH
from tracker.display import formats
from tracker.display.credits import Credit, credits_of
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import SHOWN_NAMES
from tracker.display.pages import CREDITS_PATH, CREDITS_TITLE
from tracker.sources import REFERENCES, SOURCES

URL_PATH = CREDITS_PATH
TITLE = CREDITS_TITLE
DESCRIPTION = lazy_gettext(
    "Who makes each dataset, where it comes from and how to credit it."
)


def entry_text(credit: Credit) -> str:
    """Return the Markdown of one entry: the title as a link, the licence, the citation."""
    licence = (
        f"[{credit.licence}]({credit.licence_url})"
        if credit.licence_url
        else credit.licence
    )
    return (
        f"**[{credit.title}]({credit.homepage})**  \n"
        f"{formats.join(gettext('Licence'), licence)}  \n"
        f"{formats.join(gettext('Citation'), credit.citation)}"
    )


def render(loaded: cache.Loaded) -> None:
    """Draw the thank-you sentence and one entry for each dataset.

    Args:
        loaded: The published data, from `cache.load`.
    """
    st.title(gettext("Credits"))
    st.markdown(
        gettext(
            "The data on this site comes from the teams below. The project "
            "thanks them for their work and for the right to reuse it."
        ),
        width=TEXT_WIDTH,
    )
    for credit in credits_of(loaded.listed_sources, SOURCES, SHOWN_NAMES, REFERENCES):
        st.markdown(entry_text(credit), width=TEXT_WIDTH)
