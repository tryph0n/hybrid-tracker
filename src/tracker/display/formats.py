"""Numbers, dates and country names in the language of the page.

The marks come from the generated files `locales/<code>/formats.json` (see
`scripts/make_formats.py`), not from Babel, which the image does not hold. The
language is the one that `tracker.display.i18n` uses, so a cached body under
`cache.in_language` gets the language of its argument. A language with no file
gets the English marks. An English page keeps the country names of
`tracker.countries.country_name`, because the data run matches these names in the
texts of the sources.
"""

import datetime
import functools
import json
import unicodedata
from typing import Any

from tracker import countries
from tracker.display import i18n

_PERCENT_NUMBER = "#,##0"

# Read at import, so that a test that points `i18n.LOCALES` at a folder of catalogs
# keeps the format files.
_LOCALES = i18n.LOCALES


@functools.cache
def _file(language: str) -> dict[str, Any]:
    path = _LOCALES / language / "formats.json"
    if not path.is_file():
        path = _LOCALES / i18n.DEFAULT_LANGUAGE / "formats.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _formats() -> dict[str, Any]:
    return _file(i18n.current_language())


def group_separator() -> str:
    """The mark between the thousands of a whole number in the page language."""
    return str(_formats()["group"])


def decimal_mark() -> str:
    """The mark before the decimals of a number in the page language."""
    return str(_formats()["decimal"])


def month_names(abbreviated: bool = False) -> list[str]:
    """The twelve month names of the page language, January first."""
    return list(_formats()["months"]["abbreviated" if abbreviated else "wide"])


def day_names(abbreviated: bool = False) -> list[str]:
    """The seven day names of the page language, Sunday first."""
    return list(_formats()["days"]["abbreviated" if abbreviated else "wide"])


def number(value: int) -> str:
    """Writes a whole number with the group separator of the page language.

    Args:
        value: The number.

    Returns:
        For example `1,009` in English and `1 009` (U+202F) in French.
    """
    return f"{value:,}".replace(",", group_separator())


def count_format() -> str:
    """Gives the column format of a whole number in a Streamlit table.

    The format is a printf text, the only form that a progress column writes. In
    sprintf-js (Streamlit 1.68) `,` groups the digits with a comma and `'`
    followed by a character groups them with that character.

    Returns:
        For example `%,d` in English and `%'` U+202F `,d` in French.
    """
    group = group_separator()
    return "%,d" if group == "," else f"%'{group},d"


def decimal_text(text: str) -> str:
    """Gives a stored number text with the decimal mark of the page language.

    Args:
        text: A number as the published files write it, with a point, or an
            empty text.

    Returns:
        The text, with the point replaced: `50.5` is `50,5` in French.
    """
    return text.replace(".", decimal_mark())


def percent_text(digits: str) -> str:
    """Puts a number text into the percent pattern of the page language.

    The one place of the percent sign: the text may be a Plotly placeholder such as
    `%{text:.1f}`, which the browser fills in.

    Args:
        digits: The number text, with the decimal mark already set.

    Returns:
        For example `12.3%` in English and `12,3 %` (U+00A0) in French.
    """
    return str(_formats()["percent_pattern"]).replace(_PERCENT_NUMBER, digits)


def share(fraction: float) -> str:
    """Writes a share with one decimal and the percent sign of the page language.

    Args:
        fraction: The share as a fraction of one, such as `0.123`.

    Returns:
        For example `12.3%` in English and `12,3 %` (U+00A0) in French.
    """
    digits = f"{fraction:.1%}".removesuffix("%").replace(".", decimal_mark())
    return percent_text(digits)


def join(label: str, value: str) -> str:
    """Joins a label and its value in the form of the page language.

    A label that the code writes before a value takes its join from here, because
    the check of the catalogue sees only the texts of the catalogue. A text of
    plotly.js is a text too: `join("%{y}", "%{x}")` gives a hover template.

    Args:
        label: The label.
        value: The value.

    Returns:
        The label, the colon of the page language and the value. For example
        `Date: 2025-03-03` in English and `Date : 2025-03-03` in French, where
        the space before the colon is U+00A0.
    """
    return f"{label}{_formats()['colon']} {value}"


def month_year(day: datetime.date) -> str:
    """Writes a month and a year, such as `March 2025` or `mars 2025`."""
    return f"{_formats()['months']['wide'][day.month - 1]} {day.year}"


def day_month_year(day: datetime.date) -> str:
    """Writes a day, a month and a year, such as `3 March 2025` or `3 mars 2025`.

    French writes the first day of a month `1er mars 2025`.
    """
    text = str(_formats()["first_day"]) if day.day == 1 else str(day.day)
    return f"{text} {month_year(day)}"


def country_name(code: str) -> str:
    """Names a country in the page language.

    Args:
        code: An alpha-2 code that `tracker.countries.country_name` names.

    Returns:
        The English name of `tracker.countries.country_name` on an English page,
        else the name of the language file, or the English name if the file has
        none.
    """
    names = _formats().get("countries", {})
    return str(names[code]) if code in names else countries.country_name(code)


def sort_key(name: str) -> str:
    """Gives a key that orders names by letter, ignoring accents and case.

    The key is the name in NFKD form without combining marks, then `casefold`.
    A plain sort puts "Égypte" after "Zambie", and the image has no French
    system locale for a locale sort.
    """
    decomposed = unicodedata.normalize("NFKD", name)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
