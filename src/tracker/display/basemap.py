"""What the points map takes from its tile provider: the style file, the font and the credit.

The docstring of `scripts/make_basemap_styles.py` lists what a change of provider
touches. The style files themselves are the copies of `src/static/`, named by
`reference/basemap.json`.
"""

import functools
import json
from dataclasses import dataclass
from typing import Any

from tracker.display.basemap_files import THEMES, read_files
from tracker.display.i18n import gettext
from tracker.paths import STATIC_DIR

NUMBER_FONT = "Noto Sans Bold"
"""The glyph font of the group numbers: one that the font server of both styles serves.

The font server of OpenFreeMap serves `Noto Sans Regular` and `Noto Sans Bold`, not
the fonts of the plotly.js list: a trace that draws text on this map sets
`textfont.family` to one of them, else the browser draws the text in a local font.
"""

OPENFREEMAP_URL = "https://openfreemap.org"
OPENMAPTILES_URL = "https://openmaptiles.org/"
OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"


@dataclass(frozen=True)
class CreditLink:
    """One link of the credit under the map."""

    text: str
    url: str


@dataclass(frozen=True)
class Basemap:
    """What the points map needs from the provider for one theme and one language."""

    style_file: str
    """The name of the style file in `src/static/`."""

    number_font: str
    """The glyph font of the group numbers."""

    credit: tuple[CreditLink, ...]
    """The links of the credit, in the order that the licences ask to show them."""


def basemap(dark: bool, language: str) -> Basemap:
    """The basemap of a theme and a language.

    Args:
        dark: True for the dark theme.
        language: The language code of the page, a key of the table of files.

    Returns:
        The style file, the font of the numbers and the credit links. The credit is
        the same in both themes; its OpenStreetMap text is in the language of the
        session.
    """
    theme = THEMES[1] if dark else THEMES[0]
    return Basemap(
        style_file=read_files()[theme][language],
        number_font=NUMBER_FONT,
        credit=(
            CreditLink("OpenFreeMap", OPENFREEMAP_URL),
            CreditLink("© OpenMapTiles", OPENMAPTILES_URL),
            CreditLink(gettext("© OpenStreetMap contributors"), OSM_COPYRIGHT_URL),
        ),
    )


@functools.cache
def read_style(style_file: str) -> dict[str, Any]:
    """The style of a style file, as an object, for a map that adds its own layers.

    The figures share the object, so that each one does not hold its own copy of
    the basemap: do not change it.

    Args:
        style_file: The name of the file in `src/static/`, as `Basemap.style_file`.
    """
    style: dict[str, Any] = json.loads((STATIC_DIR / style_file).read_text())
    return style
