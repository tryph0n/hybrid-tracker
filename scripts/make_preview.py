"""Draw the preview image of the static front page and write `src/static/preview.png`.

A shared link shows this image (`og:image`). It is 1200 x 630 pixels, the size
that the link previews of the main services use, with the site name, the first
sentence of the description of the NonCommercial dataset card and the address of
the site. The text comes from the code (`SITE_NAME`, `SITE_URL`, `card.INTRO`)
and the letters from the font of the app (Atkinson Hyperlegible Next), kept in
`src/static/fonts/`. The image has 16 colours, so the file stays small.

Run it from the root of the repository with
`uv run --with pillow==13.0.0 --with fonttools==4.62.1 --with brotli==1.2.1
python scripts/make_preview.py`. The pins of pillow and brotli are the versions of
`uv.lock`; the lock has no fonttools. Pillow is not a dependency of the project.
The script writes only the image.
The address of the image in the pages has a hash of the file, so a new image
gets a new address by itself.
"""

import io
import textwrap

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image, ImageDraw, ImageFont

from tracker.addresses import SITE_URL
from tracker.display.page_colours import page_colours
from tracker.display.texts import SITE_NAME
from tracker.paths import APP_FONT, STATIC_DIR
from tracker.pipeline.card import INTRO

PREVIEW = STATIC_DIR / "preview.png"
SIZE = (1200, 630)
MARGIN = 80
BACKGROUND = page_colours(False).ink
BAND = "#d9822b"
TITLE_COLOUR = "#ffffff"
TEXT_COLOUR = "#d8d7d0"
BOLD = 700
REGULAR = 400
DESCRIPTION_WIDTH = 52


def load_font(weight: int, size: int) -> ImageFont.FreeTypeFont:
    """The font of the app at one weight, as a font that Pillow can draw."""
    font = instantiateVariableFont(TTFont(APP_FONT), {"wght": weight})
    data = io.BytesIO()
    font.flavor = None
    font.save(data)
    data.seek(0)
    return ImageFont.truetype(data, size)


def main() -> None:
    """Write the preview image."""
    image = Image.new("RGB", SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, SIZE[0], 16), fill=BAND)
    title = load_font(BOLD, 96)
    body = load_font(REGULAR, 36)
    words = SITE_NAME.split()
    half = len(words) // 2
    first, second = " ".join(words[:half]), " ".join(words[half:])
    draw.text((MARGIN, 120), first, font=title, fill=TITLE_COLOUR)
    draw.text((MARGIN, 230), second, font=title, fill=TITLE_COLOUR)
    sentence = INTRO["nc"].split(". ")[0] + "."
    lines = textwrap.wrap(sentence, DESCRIPTION_WIDTH)
    for row, line in enumerate(lines):
        draw.text((MARGIN, 380 + row * 50), line, font=body, fill=TEXT_COLOUR)
    address = SITE_URL.removeprefix("https://").rstrip("/")
    draw.text((MARGIN, 570), address, font=load_font(REGULAR, 28), fill=BAND)
    image.quantize(colors=16).save(PREVIEW, optimize=True)


if __name__ == "__main__":
    main()
