"""The Data and privacy page: who receives which data of a visitor, why, for how long, and what the visitor can do."""

import streamlit as st

from app.blocks import TEXT_WIDTH
from tracker.display.pages import PRIVACY_DESCRIPTION, PRIVACY_PATH, PRIVACY_TITLE
from tracker.display.privacy import paragraph_markdown, privacy_sections

URL_PATH = PRIVACY_PATH
TITLE = PRIVACY_TITLE
DESCRIPTION = PRIVACY_DESCRIPTION


def render() -> None:
    """Draw the text of `privacy_sections`: a header for each section and its paragraphs."""
    st.title(str(TITLE))
    for section in privacy_sections():
        st.header(section.title, anchor=section.anchor)
        for item in section.paragraphs:
            st.markdown(paragraph_markdown(item), width=TEXT_WIDTH)
