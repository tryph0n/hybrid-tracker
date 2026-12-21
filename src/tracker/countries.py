"""The country rule of the tracker: which text is a country code, and the name of each."""

from typing import Any

import pycountry

KOSOVO = "XK"
"""The code of Kosovo, which ISO 3166-1 does not have."""

UNREGISTERED_CODES = {KOSOVO: "Kosovo"}
"""The codes that pycountry does not know, with their name."""

EXTRA_NAMES = {
    "kosovo": KOSOVO,
    "the netherlands": "NL",
}
"""Names that the sources write and pycountry does not know, in lower case."""


def is_country_code(text: str) -> bool:
    """Tell whether a text is an upper-case ISO 3166-1 alpha-2 code, or `XK`."""
    return text in UNREGISTERED_CODES or (
        text.isupper() and pycountry.countries.get(alpha_2=text) is not None
    )


def country_name(code: str) -> str:
    """The common name of a country from its alpha-2 code.

    Args:
        code: An upper-case alpha-2 code, or `XK`.

    Returns:
        The pycountry common name, else its name; `Kosovo` for `XK`; the code
        itself when it is not a country code.
    """
    if code in UNREGISTERED_CODES:
        return UNREGISTERED_CODES[code]
    country = pycountry.countries.get(alpha_2=code)
    if country is None:
        return code
    return str(getattr(country, "common_name", country.name))


def country_code(name: Any) -> str | None:
    """Give the alpha-2 code of a country name, or None.

    Only the name, official name and common name match, in this order, with the
    letter case ignored and no strip of spaces, then the names of `EXTRA_NAMES`.
    A code or an abbreviation (`AU`, `DEU`, `276`) does not match, because the
    `lookup` function of pycountry would read it as a code, and a code-like
    label must stop the ingest.

    Args:
        name: The country label. A value that is not text gives None.

    Returns:
        The alpha-2 code (`XK` for Kosovo), or None when the label names no
        country.
    """
    if not isinstance(name, str):
        return None
    for field in ("name", "official_name", "common_name"):
        found = pycountry.countries.get(default=None, **{field: name})
        if found is not None:
            return str(found.alpha_2)
    return EXTRA_NAMES.get(name.casefold())
