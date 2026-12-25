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


def layer_colour(style_file: str, layer_type: str, layer_id: str | None = None) -> str:
    """The `#rrggbb` colour of one layer of a style file.

    Args:
        style_file: The name of the file in `src/static/`, as `basemap.style_file`.
        layer_type: `background` (its `background-color`) or `fill` (its `fill-color`).
        layer_id: The id of the layer; None when the type has one layer.
    """
    style = json.loads((STATIC_DIR / style_file).read_text())
    (layer,) = [
        layer
        for layer in style["layers"]
        if layer["type"] == layer_type and layer_id in (None, layer["id"])
    ]
    colour = layer["paint"][f"{layer_type}-color"]
    if colour.startswith("#"):
        return colour
    red, green, blue = map(
        int,
        re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", colour).groups(),
    )
    return f"#{red:02x}{green:02x}{blue:02x}"


def land_colour(style_file: str) -> str:
    """The `#rrggbb` land colour of a style file: the colour of its `background` layer."""
    return layer_colour(style_file, "background")


def sea_colour(style_file: str) -> str:
    """The `#rrggbb` sea colour of a style file: the fill of its `water` layer."""
    return layer_colour(style_file, "fill", "water")
