"""Read a country label by its name, shared by the sources."""

from typing import Any

import pycountry


def country_code(name: Any) -> str | None:
    """Give the alpha-2 code of a country name, or None.

    Only the name, official name and common name match, in this order, with the
    letter case ignored and no strip of spaces. A code or an abbreviation (`AU`,
    `DEU`, `276`) does not match, because the `lookup` function of pycountry
    would read it as a code, and a code-like label must stop the ingest.

    Args:
        name: The country label. A value that is not text gives None.

    Returns:
        The ISO 3166-1 alpha-2 code, or None when the label names no country.
    """
    if not isinstance(name, str):
        return None
    for field in ("name", "official_name", "common_name"):
        found = pycountry.countries.get(default=None, **{field: name})
        if found is not None:
            return str(found.alpha_2)
    return None
