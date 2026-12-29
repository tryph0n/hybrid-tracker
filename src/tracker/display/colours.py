"""Colours made from a `#rrggbb` colour and an opacity.

The page, the charts and the layers of the map all use them, so the module imports
nothing from the project: `design` imports `charts`, and `charts` imports the layers.
"""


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


def rgba(colour: str, opacity: float) -> str:
    """A `#rrggbb` colour with an opacity, as `rgba()`.

    Args:
        colour: A `#rrggbb` colour.
        opacity: The share of the colour that stays, 0 to 1.
    """
    red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red}, {green}, {blue}, {opacity})"
