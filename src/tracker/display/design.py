"""The design values that the dashboard and the static front page share.

This is the one reader of `.streamlit/config.toml`, so the config stays the one
place that holds the colours, the fonts and the sizes. The content width has no
key in the `[theme]` section of Streamlit, so it is a constant here. The module
needs no Streamlit, so the data run reads it too.
"""

import tomllib
from dataclasses import dataclass
from typing import Any

from tracker.display import charts
from tracker.paths import STREAMLIT_CONFIG

CONTENT_WIDTH = 1440
"""The widest the content of a dashboard page gets, in pixels."""

THEME_KEY = "hybrid-tracker-theme"
"""The key of the local storage of the browser that holds the theme chosen on the static front page: `light` or `dark`, never an identifier. The key starts with the project name because all the project sites of one GitHub account share one origin."""

WHITE = "#FFFFFF"
"""The text colour of the main button of the front page. The config has no white
key, and white reaches 4.5:1 on the primary colour of both themes."""


PRIMARY_TINT = 0.10
"""The share of the primary colour in its tint, the background of the current language (the selected option of the language control of the dashboard)."""

CHIP_TINT = 0.08
"""The share of the text colour in the background of the change chip."""

CAPTION_OPACITY = 0.6
"""The share of the text colour in the caption colour, as the caption of the dashboard."""


@dataclass(frozen=True)
class ThemeColours:
    """The colours of one theme, as `#rrggbb` in the case of the config."""

    page: str
    """The background of the page."""

    widget: str
    """The background of the widgets, `secondaryBackgroundColor`."""

    sidebar: str
    """The background of the sidebar."""

    text: str
    border: str
    primary: str
    link: str


@dataclass(frozen=True)
class FontFace:
    """One font face of `[[theme.fontFaces]]`."""

    family: str
    url: str
    """The address in the static folder of Streamlit (`app/static/fonts/...`), not a path of the site."""

    weight: str
    style: str


@dataclass(frozen=True)
class SharedDesign:
    """The values of `[theme]` that are the same in both themes."""

    font: str
    heading_font: str
    font_faces: tuple[FontFace, ...]
    heading_sizes: tuple[str, ...]
    metric_value_size: str


def _config() -> dict[str, Any]:
    return tomllib.loads(STREAMLIT_CONFIG.read_text(encoding="utf-8"))


def _value(section: dict[str, Any], name: str, key: str) -> Any:
    """Read one key of a section of the config.

    Raises:
        KeyError: The key is missing; the message names the key and the section.
    """
    if key not in section:
        raise KeyError(f"{STREAMLIT_CONFIG}: [{name}] has no value for {key}")
    return section[key]


def theme_colours(dark: bool) -> ThemeColours:
    """The colours of one theme.

    Args:
        dark: True for `[theme.dark]`, False for `[theme.light]`.

    Raises:
        KeyError: A key of the theme is missing in the config; the message names it.
    """
    mode = "dark" if dark else "light"
    theme = _config().get("theme", {}).get(mode, {})
    sidebar = theme.get("sidebar", {})
    name = f"theme.{mode}"
    return ThemeColours(
        page=_value(theme, name, "backgroundColor"),
        widget=_value(theme, name, "secondaryBackgroundColor"),
        sidebar=_value(sidebar, f"{name}.sidebar", "backgroundColor"),
        text=_value(theme, name, "textColor"),
        border=_value(theme, name, "borderColor"),
        primary=_value(theme, name, "primaryColor"),
        link=_value(theme, name, "linkColor"),
    )


def shared_design() -> SharedDesign:
    """The fonts, the font faces and the sizes of `[theme]`.

    Raises:
        KeyError: A key is missing in the config; the message names it.
    """
    theme = _config().get("theme", {})
    faces = tuple(
        FontFace(
            family=_value(face, "theme.fontFaces", "family"),
            url=_value(face, "theme.fontFaces", "url"),
            weight=_value(face, "theme.fontFaces", "weight"),
            style=_value(face, "theme.fontFaces", "style"),
        )
        for face in _value(theme, "theme", "fontFaces")
    )
    return SharedDesign(
        font=_value(theme, "theme", "font"),
        heading_font=_value(theme, "theme", "headingFont"),
        font_faces=faces,
        heading_sizes=tuple(_value(theme, "theme", "headingFontSizes")),
        metric_value_size=_value(theme, "theme", "metricValueFontSize"),
    )


def blend(top: str, below: str, opacity: float) -> str:
    """The `#rrggbb` colour of `top` at `opacity` over `below`, both `#rrggbb`.

    CSS cannot give a solid colour that is a share of another colour on a
    known background, and a transparent colour has a contrast that depends on
    what is behind it, so the page uses the mixed solid colour.
    """
    mixed = (
        round(
            int(top[i : i + 2], 16) * opacity
            + int(below[i : i + 2], 16) * (1 - opacity)
        )
        for i in (1, 3, 5)
    )
    return "#" + "".join(f"{value:02x}" for value in mixed)


def page_theme(dark: bool) -> charts.Theme:
    """The chart theme of one page theme, with the page colours of the config."""
    colours = theme_colours(dark)
    return charts.theme_of(dark, colours.page, colours.text, colours.border)
