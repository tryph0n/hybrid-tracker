"""The footer that the entry point draws after every page."""

import streamlit as st

from app import cache, navigation, page_about, page_credits, page_data, page_privacy
from app.blocks import ABOUT_ICON, CREDITS_ICON, DATA_ICON, PRIVACY_ICON
from tracker import __version__
from tracker.display.hub import REPO_ID, UNREACHABLE
from tracker.display.pages import DOCUMENTATION_LABEL, ERROR_LABEL, SOURCE_LABEL
from tracker.display.texts import footer_line, footer_text, refresh_of
from tracker.sources import (
    DOCUMENTATION_URL,
    ERROR_FORM_URL,
    REPOSITORY_URL,
)


def render(loaded: cache.Loaded, url_path: str) -> None:
    """Draw a divider, the row of links and the data line.

    The links to the pages of the app carry no query parameter, so a click opens
    the page as the menu does and the filters of the session stay. The data line
    gives the revision of the data and its date (or the notice of a failed read,
    as a paragraph), the refresh line, the version of the app and the licences.
    The Overview leaves out the refresh line, because it shows it under its
    figures.

    Args:
        loaded: The published data, from `cache.load`.
        url_path: The address path of the page that was drawn, empty for the
            Overview, which is the default page.
    """
    st.divider(gap="small")
    with st.container(horizontal=True, key="footer-links"):
        for path, label, icon in [
            (page_data.URL_PATH, str(page_data.TITLE), DATA_ICON),
            (page_credits.URL_PATH, str(page_credits.TITLE), CREDITS_ICON),
            (page_about.URL_PATH, str(page_about.TITLE), ABOUT_ICON),
            (page_privacy.URL_PATH, str(page_privacy.TITLE), PRIVACY_ICON),
        ]:
            st.page_link(navigation.page_of(loaded, path), label=label, icon=icon)
        for url, label, icon in [
            (ERROR_FORM_URL, str(ERROR_LABEL), ":material/flag:"),
            (REPOSITORY_URL, str(SOURCE_LABEL), ":material/code:"),
            (DOCUMENTATION_URL, str(DOCUMENTATION_LABEL), ":material/description:"),
        ]:
            st.page_link(url, label=label, icon=icon)
    note, failed = footer_text(
        repo_id=REPO_ID,
        revision=loaded.revision,
        revision_date=loaded.revision_date,
        configured=loaded.configured,
        hub_failure=loaded.hub_failure,
        unreachable=UNREACHABLE,
        from_snapshot=loaded.from_snapshot,
    )
    refresh = None
    if not navigation.is_overview(url_path):
        refresh = refresh_of(loaded.quality, len(loaded.published))
    line = footer_line(note, refresh, __version__)
    if failed:
        st.markdown(line)
    else:
        st.caption(line)
