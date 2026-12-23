"""WCAG colour maths, the page colours of the config and the land colour of the basemap styles, for the contrast tests."""

import json
import re
import tomllib

from tracker.display import charts
from tracker.paths import STATIC_DIR, STREAMLIT_CONFIG


def config_colours(dark: bool) -> dict[str, str]:
    """The `backgroundColor`, `textColor` and `borderColor` of `[theme.light]` or `[theme.dark]` in `.streamlit/config.toml`.

    The tests take every page colour from here, not from a typed value.
    """
    config = tomllib.loads(STREAMLIT_CONFIG.read_text(encoding="utf-8"))
    section = config["theme"]["dark" if dark else "light"]
    return {
        key: section[key] for key in ("backgroundColor", "textColor", "borderColor")
    }


def config_theme(dark: bool) -> charts.Theme:
    """The chart theme built from the page colours of the config, as the tests read it."""
    colours = config_colours(dark)
    return charts.theme_of(
        dark,
        colours["backgroundColor"],
        colours["textColor"],
        colours["borderColor"],
    )


def luminance(color: str) -> float:
    """The relative luminance of a `#rrggbb` colour (WCAG 2.2)."""
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: str, second: str) -> float:
    """The contrast ratio of two `#rrggbb` colours (WCAG 2.2)."""
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def blend(top: str, below: str, opacity: float) -> str:
    """The `#rrggbb` colour of `top` at `opacity` over `below`."""
    mixed = (
        round(
            int(top[i : i + 2], 16) * opacity
            + int(below[i : i + 2], 16) * (1 - opacity)
        )
        for i in (1, 3, 5)
    )
    return "#" + "".join(f"{value:02x}" for value in mixed)


def land_colour(style_file: str) -> str:
    """The `#rrggbb` land colour of a style file: the colour of its `background` layer.

    Args:
        style_file: The name of the file in `src/static/`, as `basemap.style_file`.
    """
    style = json.loads((STATIC_DIR / style_file).read_text())
    (layer,) = [layer for layer in style["layers"] if layer["type"] == "background"]
    colour = layer["paint"]["background-color"]
    if colour.startswith("#"):
        return colour
    red, green, blue = map(
        int, re.fullmatch(r"rgb\((\d+),(\d+),(\d+)\)", colour).groups()
    )
    return f"#{red:02x}{green:02x}{blue:02x}"
