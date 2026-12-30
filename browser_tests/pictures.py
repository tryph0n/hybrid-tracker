"""Read the colours of a picture, for the tests that look at a printed page."""

from typing import Any

from PIL import Image


def colour_counts(picture: Image.Image) -> dict[Any, int]:
    """The number of pixels of each colour of the picture."""
    colours = picture.getcolors(picture.width * picture.height) or []
    return {colour: count for count, colour in colours}


def colours_of(picture: Image.Image, pixels: int = 1) -> set[Any]:
    """The colours that at least this number of pixels have."""
    return {c for c, count in colour_counts(picture).items() if count >= pixels}
