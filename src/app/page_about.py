"""The About page: who maintains the project, the licences and how to contribute."""

from collections.abc import Callable

import streamlit as st

from app import page_credits
from app.blocks import CREDITS_ICON, TEXT_WIDTH
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.pages import ABOUT_PATH, ABOUT_TITLE
from tracker.sources import (
    DATASETS,
    LICENSE_URL,
    MAINTAINER,
    REPOSITORY_URL,
    dataset_url,
)

URL_PATH = ABOUT_PATH
TITLE = ABOUT_TITLE
DESCRIPTION = lazy_gettext(
    "Who maintains the project, the licences and how to contribute."
)


def dataset_link(family: str) -> str:
    """Return the Markdown link to the Hub page of the dataset of a licence family."""
    return f"[{DATASETS[family]}]({dataset_url(family)})"


def render(page_of: Callable[[str], st.Page]) -> None:
    """Draw the maintainer, the licences and the way to contribute.

    Args:
        page_of: Gives the page of an address path, for the link to the Credits page.
    """
    st.title(gettext("About"))
    st.markdown(gettext("Maintainer: {name}").format(name=MAINTAINER), width=TEXT_WIDTH)

    st.header(gettext("Licences"))
    st.markdown(
        gettext("Code: [Apache License 2.0]({url})").format(url=LICENSE_URL),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext("Open dataset: CC BY 4.0, on the Hub as {dataset}").format(
            dataset=dataset_link("open")
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext("NonCommercial dataset: CC BY-NC 4.0, on the Hub as {dataset}").format(
            dataset=dataset_link("nc")
        ),
        width=TEXT_WIDTH,
    )
    st.page_link(
        page_of(page_credits.URL_PATH),
        label=str(page_credits.TITLE),
        icon=CREDITS_ICON,
    )

    st.header(gettext("Contribute"))
    st.markdown(
        gettext(
            "Issues are welcome. Pull requests are not accepted: each change "
            "starts from an issue that the maintainer decides."
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext("[Open an issue]({url}) with the form that fits.").format(
            url=f"{REPOSITORY_URL}/issues/new/choose"
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext("To report a vulnerability, read the [security policy]({url}).").format(
            url=f"{REPOSITORY_URL}/blob/main/SECURITY.md"
        ),
        width=TEXT_WIDTH,
    )
