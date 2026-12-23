"""Write the language files of the app from the Babel locale data.

Each language of the switch (`app.language.LANGUAGES`) has one file,
`src/tracker/locales/<code>/formats.json`, with the month names, the day names,
the decimal mark, the group separator and the percent pattern of the language,
the text that goes before the space and the value of a label that the code joins
to a value and the text of the first day of a month (`FORMS` below, because the
Babel data has no such forms), and, for a
language other than English, the name of each country that
`tracker.countries.country_name` names. The app reads these files and never
imports Babel, because Babel is a development dependency and is not in the
image.

The lists of days start on Sunday, as plotly.js reads them, while Babel starts
on Monday; the file states this order in `days.order`.

Usage (from the repository root):
    uv run python scripts/make_formats.py write
    uv run python scripts/make_formats.py check
"""

import json
import sys
from pathlib import Path

import pycountry
from babel import Locale

from tracker.countries import UNREGISTERED_CODES
from tracker.display import i18n
from tracker.display.i18n import LANGUAGES
from tracker.paths import ROOT

FILE_NAME = "formats.json"
DAY_ORDER = "sunday first"
SUNDAY = 6
"""The key of Sunday in the day names of Babel, which start on Monday (0)."""

FORMS = {
    "en": {"colon": ":", "first_day": "1"},
    "fr": {"colon": "\u00a0:", "first_day": "1er"},
}
"""The forms that the Babel data does not hold, for each language.

`colon` is the text between a label and the space before its value: French
writes a no-break space (U+00A0) before the colon. `first_day` is the text of the
first day of a month: the Babel date pattern writes every day as a number.
"""


def path_of(language: str) -> Path:
    """The language file of a language code."""
    return ROOT / "src" / "tracker" / "locales" / language / FILE_NAME


def country_codes() -> list[str]:
    """The codes that `tracker.countries.country_name` names, in order."""
    return sorted({c.alpha_2 for c in pycountry.countries} | set(UNREGISTERED_CODES))


def build(language: str) -> dict:
    """The content of the file of a language, from the Babel data.

    Args:
        language: A code of `LANGUAGES`.

    Returns:
        The content to write as JSON.

    Raises:
        ValueError: A country code has no name in the language.
    """
    locale = Locale.parse(language)
    names = {}
    for width in ("wide", "abbreviated"):
        names[width] = {
            "months": [locale.months["format"][width][m] for m in range(1, 13)],
            "days": [locale.days["format"][width][d] for d in [SUNDAY, *range(SUNDAY)]],
        }
    symbols = locale.number_symbols["latn"]
    content: dict = {
        "language": language,
        "months": {w: names[w]["months"] for w in names},
        "days": {"order": DAY_ORDER, **{w: names[w]["days"] for w in names}},
        "decimal": symbols["decimal"],
        "group": symbols["group"],
        "percent_pattern": locale.percent_formats[None].pattern,
        **FORMS[language],
    }
    if language != i18n.DEFAULT_LANGUAGE:
        missing = [c for c in country_codes() if c not in locale.territories]
        if missing:
            raise ValueError(f"No {language} name for the codes {missing}")
        content["countries"] = {c: str(locale.territories[c]) for c in country_codes()}
    return content


def render(language: str) -> str:
    """The text of the file of a language: ASCII JSON, so each mark is visible."""
    return json.dumps(build(language), indent=1) + "\n"


def stale() -> list[str]:
    """The codes of the languages whose committed file differs from the Babel data."""
    return [
        code
        for code in LANGUAGES
        if not path_of(code).is_file() or path_of(code).read_text() != render(code)
    ]


def main(argv: list[str]) -> int:
    """Run `write` or `check`; return the exit code."""
    if argv not in (["write"], ["check"]):
        sys.stderr.write(__doc__ or "")
        return 2
    if argv == ["write"]:
        for code in LANGUAGES:
            path_of(code).parent.mkdir(parents=True, exist_ok=True)
            path_of(code).write_text(render(code))
        return 0
    old = stale()
    if old:
        sys.stderr.write(f"Out of date: {', '.join(old)}. Run `write`.\n")
    return 1 if old else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
