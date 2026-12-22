"""The query string of the filters of the sidebar: which values the address carries."""

from urllib.parse import urlencode

from tracker.schema import (
    ATTRIBUTIONS,
    CATEGORIES,
    CATEGORY_DOMAINS,
    DOMAINS,
)

DEFAULT_STATUSES = ["confirmed", "unconfirmed"]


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
    return share_query(values, filter_defaults(published, list(values["domains"])))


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
        "period": "all",
        "sources": published,
        "domains": DOMAINS,
        "categories": categories_of(DOMAINS if domains is None else domains),
        "actors": [],
        "attributions": ATTRIBUTIONS,
        "statuses": DEFAULT_STATUSES,
        "countries": [],
    }
