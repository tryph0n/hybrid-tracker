"""WCAG colour maths and the land colours of the basemaps, for the contrast tests."""

LIGHT_LAND = "#f2efe9"
DARK_LAND = "#0c0c0c"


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
