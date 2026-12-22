# /// script
# requires-python = ">=3.13"
# dependencies = ["fonttools==4.62.1", "brotli==1.2.1"]
# ///
"""Draw the wordmark of the site as letter paths and write `src/static/logo.svg`.

Streamlit draws the logo as an image, and an SVG drawn as an image loads no
font, so each letter is a path taken from the font of the app (Atkinson
Hyperlegible Next, weight 600), not a `<text>` element. The name is on two
lines so that the letters keep a readable height in the width of the sidebar.
The letters have one colour on a transparent background, with no margin around
them: the viewBox is the box of the letters.

Run it with `uv run scripts/make_logo.py`. The script reads the font in
`src/static/fonts/` and writes only the logo file.
"""

import math
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

STATIC = Path(__file__).resolve().parents[1] / "src" / "static"
FONT = STATIC / "fonts" / "AtkinsonHyperlegibleNext-wght.woff2"
LOGO = STATIC / "logo.svg"
LINES = ("Europe Hybrid", "Incidents Tracker")
COLOUR = "#606AD6"
WEIGHT = 600
LINE_GAP = 1.25


def main() -> None:
    """Write the logo file."""
    font = instantiateVariableFont(TTFont(FONT), {"wght": WEIGHT})
    glyphs = font.getGlyphSet()
    cmap = font.getBestCmap()
    size = font["head"].unitsPerEm
    pen = SVGPathPen(glyphs, ntos=lambda value: f"{value:.0f}")
    box = BoundsPen(glyphs)
    for row, text in enumerate(LINES):
        x = 0
        baseline = row * size * LINE_GAP
        for char in text:
            name = cmap[ord(char)]
            transform = (1, 0, 0, -1, x, baseline)
            glyphs[name].draw(TransformPen(pen, transform))
            glyphs[name].draw(TransformPen(box, transform))
            x += glyphs[name].width
    left, top, right, bottom = box.bounds
    left, top = math.floor(left), math.floor(top)
    right, bottom = math.ceil(right), math.ceil(bottom)
    width, height = right - left, bottom - top
    LOGO.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{left:.0f} {top:.0f} {width:.0f} {height:.0f}" '
        f'width="{width / size * 20:.0f}" height="{height / size * 20:.0f}">'
        f'<path fill="{COLOUR}" d="{pen.getCommands()}"/></svg>\n'
    )


if __name__ == "__main__":
    main()
