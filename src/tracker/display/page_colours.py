"""The page colours of the app theme, read from `.streamlit/config.toml`.

The chart theme, the static front page and its preview image take their surface,
ink and border colours from here, so the config stays the one place that holds
them. The module needs no Streamlit, so the data run reads it too.
"""

import tomllib
from typing import NamedTuple

from tracker.display import charts
from tracker.paths import STREAMLIT_CONFIG


class PageColours(NamedTuple):
    """The page colours of one theme, as `#rrggbb` in the case of the config."""

    surface: str
    ink: str
    border: str


KEYS = ("backgroundColor", "textColor", "borderColor")
"""The keys of `[theme.light]` and `[theme.dark]` that this module reads."""


def page_colours(dark: bool) -> PageColours:
    """The surface, ink and border colours of one theme.

    Args:
        dark: True for `[theme.dark]`, False for `[theme.light]`.

    Raises:
        KeyError: A key of the theme is missing in the config; the message names it.
    """
    name = "dark" if dark else "light"
    config = tomllib.loads(STREAMLIT_CONFIG.read_text(encoding="utf-8"))
    section = config.get("theme", {}).get(name, {})
    missing = [key for key in KEYS if key not in section]
    if missing:
        raise KeyError(
            f"{STREAMLIT_CONFIG}: [theme.{name}] has no value for {', '.join(missing)}"
        )
    return PageColours(*(section[key] for key in KEYS))


def page_theme(dark: bool) -> charts.Theme:
    """The chart theme of one page theme, with the page colours of the config."""
    return charts.theme_of(dark, *page_colours(dark))
