"""The query string of the filters of the sidebar: which values the address carries."""

from urllib.parse import urlencode

from tracker.display.views import DEFAULT_STATUSES
from tracker.schema import (
    ATTRIBUTIONS,
    CATEGORIES,
    CATEGORY_DOMAINS,
    DOMAINS,
)

PERIOD_KEY = "period"
"""The key of the Period filter of the sidebar, also its name in the address."""

SOURCES_KEY = "sources"
"""The key of the Sources filter of the sidebar, also its name in the address."""

DOMAINS_KEY = "domains"
"""The key of the Domain filter of the sidebar, also its name in the address."""

CATEGORIES_KEY = "categories"
"""The key of the Category filter of the sidebar, also its name in the address."""

ACTORS_KEY = "actors"
"""The key of the Actor filter of the sidebar, also its name in the address."""

ATTRIBUTION_KEY = "attributions"
"""The key of the Attribution filter of the sidebar, also its name in the address."""

STATUSES_KEY = "statuses"
"""The key of the Event status filter of the sidebar, also its name in the address."""

COUNTRIES_KEY = "countries"
"""The key of the Countries filter of the sidebar, also its name in the address."""


def share_query(
    values: dict[str, str | list[str]], defaults: dict[str, str | list[str]]
) -> str:
    """Return the query string that restores the filters, without the defaults.

    A filter at its default has no parameter, as the widget binding removes it
    from the address. A list emptied by the visitor gives an empty parameter,
    which clears the widget when the link is opened.

    Args:
        values: The value of each bound filter, by its key.
        defaults: The default of each bound filter, by its key.

    Returns:
        The encoded query string, empty when every filter is at its default.
    """
    pairs: list[tuple[str, str]] = []
    for key, value in values.items():
        if isinstance(value, list):
            if set(value) == set(defaults[key]):
                continue
            pairs.extend((key, item) for item in value or [""])
        elif value != defaults[key]:
            pairs.append((key, value))
    return urlencode(pairs)


def view_query(values: dict[str, str | list[str]], published: list[str]) -> str:
    """Return the query string of the filters of a view, as the address of the page holds it.

    The default of the Category depends on the chosen domains, so the defaults
    are read for the domains of `values`.

    Args:
        values: The value of each filter, by its key.
        published: The sources that the data holds, in the source order.
    """
    return share_query(values, filter_defaults(published, list(values[DOMAINS_KEY])))


def categories_of(domains: list[str]) -> list[str]:
    """Return every category of the chosen domains, in the order of the schema."""
    return [c for c in CATEGORIES if CATEGORY_DOMAINS[c] in domains]


def filter_defaults(
    published: list[str], domains: list[str] | None = None
) -> dict[str, str | list[str]]:
    """Return the default of each filter, by its key.

    The address binding, the start values and the reset all read these values.

    Args:
        published: The sources that the data holds, in the source order.
        domains: The chosen domains, which give the category options. Every
            domain when None.

    Returns:
        The default of each filter. The default of the Category is every
        category of the chosen domains.
    """
    return {
        PERIOD_KEY: "all",
        SOURCES_KEY: published,
        DOMAINS_KEY: DOMAINS,
        CATEGORIES_KEY: categories_of(DOMAINS if domains is None else domains),
        ACTORS_KEY: [],
        ATTRIBUTION_KEY: ATTRIBUTIONS,
        STATUSES_KEY: DEFAULT_STATUSES,
        COUNTRIES_KEY: [],
    }
