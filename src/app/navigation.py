"""The pages of the dashboard and their navigation."""

from functools import partial

import streamlit as st

from app import (
    cache,
    page_about,
    page_actors,
    page_countries,
    page_credits,
    page_data,
    page_incidents,
    page_map,
    page_overview,
    page_privacy,
)
from tracker.display.texts import SITE_NAME


def pages(loaded: cache.Loaded) -> list[st.Page]:
    """Return the pages of the navigation, the first one is the default.

    A new page adds one `st.Page` here: its `url_path` is unique, has no `/`
    and is the same in every language. A page that links to another one gets
    `partial(page_of, loaded)` and calls it with the address path of its target.

    Args:
        loaded: The published data, which each page reads.
    """
    return [
        st.Page(
            partial(
                page_overview.render,
                loaded,
                partial(page_of, loaded),
            ),
            title=str(page_overview.TITLE),
            help=str(page_overview.DESCRIPTION),
            url_path=page_overview.URL_PATH,
            default=True,
        ),
        st.Page(
            partial(page_map.render, loaded, partial(page_of, loaded)),
            title=str(page_map.TITLE),
            help=str(page_map.DESCRIPTION),
            url_path=page_map.URL_PATH,
        ),
        st.Page(
            partial(page_countries.render, loaded, partial(page_of, loaded)),
            title=str(page_countries.TITLE),
            help=str(page_countries.DESCRIPTION),
            url_path=page_countries.URL_PATH,
        ),
        st.Page(
            partial(page_actors.render, loaded, partial(page_of, loaded)),
            title=str(page_actors.TITLE),
            help=str(page_actors.DESCRIPTION),
            url_path=page_actors.URL_PATH,
        ),
        st.Page(
            partial(page_incidents.render, loaded),
            title=str(page_incidents.TITLE),
            help=str(page_incidents.DESCRIPTION),
            url_path=page_incidents.URL_PATH,
        ),
        st.Page(
            partial(page_data.render, loaded, partial(page_of, loaded)),
            title=str(page_data.TITLE),
            help=str(page_data.DESCRIPTION),
            url_path=page_data.URL_PATH,
        ),
        st.Page(
            partial(page_credits.render, loaded),
            title=str(page_credits.TITLE),
            help=str(page_credits.DESCRIPTION),
            url_path=page_credits.URL_PATH,
            visibility="hidden",
        ),
        st.Page(
            partial(page_about.render, partial(page_of, loaded)),
            title=str(page_about.TITLE),
            help=str(page_about.DESCRIPTION),
            url_path=page_about.URL_PATH,
            visibility="hidden",
        ),
        st.Page(
            page_privacy.render,
            title=str(page_privacy.TITLE),
            help=str(page_privacy.DESCRIPTION),
            url_path=page_privacy.URL_PATH,
            visibility="hidden",
        ),
    ]


NO_FILTER_PAGES = frozenset(
    {
        page_data.URL_PATH,
        page_credits.URL_PATH,
        page_about.URL_PATH,
        page_privacy.URL_PATH,
    }
)
"""The address paths of the pages that use none of the filters of the sidebar.

A new page says here whether it reads the filters: it is listed when it does
not. The entry point reads this and gives the answer to the sidebar, which
cannot import this module (it imports every page, and a page imports the sidebar).
"""


def uses_filters(url_path: str) -> bool:
    """Say whether the page with this address path reads the filters.

    Args:
        url_path: The `url_path` of the page, as `st.Page` gives it.
    """
    return url_path not in NO_FILTER_PAGES


def is_overview(url_path: str) -> bool:
    """Say whether this address path is the one of the Overview, the default page.

    Streamlit gives the default page the empty path, not its `url_path` option.
    """
    return url_path == ""


def document_title(page: st.Page) -> str:
    """Return the title that the browser shows for a page, in the language of the session.

    A page is named in the tab, the history and by a screen reader through it
    (WCAG 2.2, 2.4.2). The Overview, the default page, has the site name alone,
    because its heading is the site name.

    Args:
        page: The page that the visitor chose, from `st.navigation`.
    """
    if is_overview(page.url_path):
        return SITE_NAME
    return f"{page.title} - {SITE_NAME}"


def page_of(loaded: cache.Loaded, url_path: str) -> st.Page:
    """Return the page of the navigation with this address path.

    `st.page_link` and `st.switch_page` take a `Page` for a page built from a
    function, so a link names its target through this function.

    Args:
        loaded: The published data, as for `pages`.
        url_path: The `url_path` of the page.

    Raises:
        KeyError: No page has this address path.
    """
    wanted_overview = url_path == page_overview.URL_PATH
    for page in pages(loaded):
        if page.url_path == url_path or (
            wanted_overview and is_overview(page.url_path)
        ):
            return page
    raise KeyError(url_path)
