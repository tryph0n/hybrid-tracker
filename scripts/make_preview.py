"""Draw the preview image of the static front page and write `src/static/preview.png`.

A shared link shows this image (`og:image`). It is 1200 x 630 pixels, the size
that the link previews of the main services use, with the site name, the first
sentence of the description of the NonCommercial dataset card and the address of
the site. The text comes from the code (`SITE_NAME`, `SITE_URL`, `card.INTRO`)
and the letters from the font of the app (Atkinson Hyperlegible Next), kept in
`src/static/fonts/`.

A link shows one fixed image, which cannot follow the theme of the reader, so
the card is drawn twice, once in each theme, and a straight line from the bottom
left corner to the top right corner joins them: the light theme at the top left,
the dark theme at the bottom right. A letter on the line changes colour at the
line. Every colour comes from `theme_colours` (`.streamlit/config.toml`): `page`,
`text` and `primary` of each theme, and the `link` of the dark theme for the
address, which lies wholly on the dark side. The text starts at `MARGIN`, so the
line passes the address at 8 pixels or more. The image has `COLOURS` colours, so
the file stays small and the colours of both themes stay exact (16 colours
changed some of them).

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
from tracker.display.design import theme_colours
from tracker.display.texts import SITE_NAME
from tracker.paths import APP_FONT, STATIC_DIR
from tracker.pipeline.card import intro_sentence

PREVIEW = STATIC_DIR / "preview.png"
SIZE = (1200, 630)
MARGIN = 120
BAND_HEIGHT = 16
COLOURS = 128
SMOOTHING = 4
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


def draw_card(dark: bool) -> Image.Image:
    """The whole card in one theme: the band, the name, the sentence and the address."""
    colours = theme_colours(dark)
    image = Image.new("RGB", SIZE, colours.page)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, SIZE[0], BAND_HEIGHT - 1), fill=colours.primary)
    title = load_font(BOLD, 96)
    body = load_font(REGULAR, 36)
    words = SITE_NAME.split()
    half = len(words) // 2
    first, second = " ".join(words[:half]), " ".join(words[half:])
    draw.text((MARGIN, 120), first, font=title, fill=colours.text)
    draw.text((MARGIN, 230), second, font=title, fill=colours.text)
    lines = textwrap.wrap(intro_sentence("nc"), DESCRIPTION_WIDTH)
    for row, line in enumerate(lines):
        draw.text((MARGIN, 380 + row * 50), line, font=body, fill=colours.text)
    address = SITE_URL.removeprefix("https://").rstrip("/")
    draw.text((MARGIN, 570), address, font=load_font(REGULAR, 28), fill=colours.link)
    return image


def dark_side_mask() -> Image.Image:
    """The mask of the triangle under the line from the bottom left to the top right corner.

    It is drawn larger and reduced, so that the edge is smooth.
    """
    width, height = (side * SMOOTHING for side in SIZE)
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).polygon([(0, height), (width, height), (width, 0)], fill=255)
    return mask.resize(SIZE, Image.Resampling.LANCZOS)


def main() -> None:
    """Write the preview image."""
    card = Image.composite(draw_card(True), draw_card(False), dark_side_mask())
    card.quantize(colors=COLOURS, dither=Image.Dither.NONE).save(PREVIEW, optimize=True)


if __name__ == "__main__":
    main()
