"""The static front page: one HTML page per language, built from the published tables.

The page is a second front end on the same core as the dashboard. It takes the
tables of the default filters (`views.default_filters`), the four headline
figures (`texts.figure_values`), the timeline and the points map from the same
functions as the pages of the dashboard, and writes them as Plotly HTML. It has no
Streamlit code and imports nothing from `src/app/`, so it runs where Streamlit is
not installed. The page shows the state of the last data run, not live data.

The site folder holds `index.html` (a redirect to the English page), `<language>/index.html`,
the script `plotly.min.js`, the preview image `preview.png`, the style sheet `site.css` that every page loads,
`fonts/` with the font file and its licence, and `static/` with the style file of
the basemap, which the map reads from the site.
"""

import hashlib
import html
import logging
import shutil
from pathlib import Path, PurePosixPath
from string import Template
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs

from tracker import clock
from tracker.addresses import DASHBOARD_URL, SITE_URL
from tracker.display import charts, i18n
from tracker.display.design import (
    CONTENT_WIDTH,
    WHITE,
    FontFace,
    page_theme,
    shared_design,
    theme_colours,
)
from tracker.display.hub import Published
from tracker.display.steps import map_inputs, timeline_inputs
from tracker.display.texts import (
    SITE_NAME,
    TILE_LABELS,
    ChartNotes,
    figure_values,
    refresh_of,
    shown_timeline_notes,
    timeline_title,
)
from tracker.display.views import (
    coordinate_coverage,
    default_filters,
    prepare_events,
    published_sources,
    registry_tables,
)
from tracker.errors import UserError
from tracker.paths import STATIC_DIR
from tracker.sources import SOURCES

logger = logging.getLogger(__name__)

STYLE_FILE = "site.css"
"""The name of the style sheet at the root of the site, read by each page."""

PLOTLY_FILE = "plotly.min.js"
"""The name of the plotly.js file at the root of the site, read by each page."""

STATIC_FOLDER = "static"
"""The folder of the site that holds the style file of the basemap."""

FONTS_FOLDER = "fonts"
"""The folder of the site that holds the font file and its licence file. It is not
`static/`, which holds only the style files of the basemap."""

PREVIEW_FILE = "preview.png"
"""The name of the preview image at the root of the site."""

PREVIEW_SOURCE = STATIC_DIR / PREVIEW_FILE
"""The preview image kept in the repository, 1200 x 630 pixels, under 300 KB."""

OG_LOCALES = {"en": "en_GB", "fr": "fr_FR"}
"""The Open Graph locale of each language of the site, as language_TERRITORY."""

STYLE = Template(
    """@font-face{font-family:$face;src:url($font_file) format("woff2");\
font-weight:$weight;font-style:$style;font-display:swap}
:root{color-scheme:light dark;$light}
@media (prefers-color-scheme: dark){:root{$dark}}
body{font-family:$font;line-height:1.5;margin:0;\
color:var(--text);background:var(--page)}
h1,h2,h3,h4,h5,h6{font-family:$heading_font}
$headings
main{max-width:${width}px;margin:0 auto;padding:1rem}
a{color:var(--link)}
a:focus-visible,button:focus-visible,.modebar-btn:focus-visible{\
outline:2px solid var(--link);outline-offset:2px}
nav{display:flex;justify-content:space-between;align-items:center}
section,.figures li{border:1px solid var(--border);border-radius:.5rem;\
padding:.75rem;margin:1rem 0}
.figures{display:flex;flex-wrap:wrap;gap:1rem;margin:1rem 0;padding:0;list-style:none}
.figures li{flex:1 1 10rem;margin:0}
.figures .value{display:block;font-size:$metric_size;font-weight:600}
.button{display:inline-block;margin:.5rem 0;padding:.5rem 1rem;border-radius:.5rem;\
background:var(--primary);color:var(--button-text);text-decoration:none}
footer{margin-top:2rem;font-size:.875rem}
"""
)
"""The style sheet of the site, with the design values of `.streamlit/config.toml` filled in by `style_sheet`."""


def colour_variables(dark: bool) -> str:
    """The custom properties of one theme: the colours of the config and the white of the button text."""
    colours = theme_colours(dark)
    values = {
        "page": colours.page,
        "text": colours.text,
        "border": colours.border,
        "primary": colours.primary,
        "link": colours.link,
        "button-text": WHITE,
    }
    return ";".join(f"--{name}:{value}" for name, value in values.items())


def body_face() -> FontFace:
    """The font face of the body font of the config, the one that the page loads from the site.

    Raises:
        ValueError: The config has no face for the body font, or several.
    """
    shared = shared_design()
    (face,) = [f for f in shared.font_faces if f.family in shared.font]
    return face


def style_sheet() -> str:
    """The style sheet of the site: the colours of both themes, the fonts, the sizes and the width of the config.

    The light colours are the base, the dark colours apply under
    `prefers-color-scheme: dark`, and `color-scheme` follows the same setting.
    """
    shared = shared_design()
    face = body_face()
    headings = "\n".join(
        f"h{level}{{font-size:{size}}}"
        for level, size in enumerate(shared.heading_sizes, start=1)
    )
    return STYLE.substitute(
        face=f'"{face.family}"',
        font_file=f"{FONTS_FOLDER}/{PurePosixPath(face.url).name}",
        weight=face.weight,
        style=face.style,
        light=colour_variables(False),
        dark=colour_variables(True),
        font=shared.font,
        heading_font=shared.heading_font,
        headings=headings,
        metric_size=shared.metric_value_size,
        width=CONTENT_WIDTH,
    )


def preview_url() -> str:
    """The absolute address of the preview image, the `og:image` of each page.

    The query string is a short hash of the image, so it changes when the image
    changes. The services that show a link preview keep each image in a cache by
    address, and a new address makes them fetch the new image.
    """
    version = hashlib.sha256(PREVIEW_SOURCE.read_bytes()).hexdigest()[:8]
    return f"{SITE_URL}{PREVIEW_FILE}?v={version}"


def page_url(code: str) -> str:
    """The absolute address of the page of a language."""
    return f"{SITE_URL}{code}/"


def head_tags(code: str, title: str, description: str) -> str:
    """The head of a page, with the tags that a link preview reads first.

    Args:
        code: The language code of the page.
        title: The title of the page.
        description: The description of the page, one sentence.
    """
    tags = {
        "og:title": title,
        "og:description": description,
        "og:url": page_url(code),
        "og:image": preview_url(),
        "og:type": "website",
        "og:locale": OG_LOCALES[code],
    }
    meta = "\n".join(
        f'<meta property="{name}" content="{html.escape(value, quote=True)}">'
        for name, value in tags.items()
    )
    return (
        f'<meta charset="utf-8">\n{meta}\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        f'<meta name="description" content="{html.escape(description, quote=True)}">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n"
        f'<link rel="stylesheet" href="../{STYLE_FILE}">'
    )


def figures_list(shown_values: dict[str, str]) -> str:
    """The headline figures as a list, in the order and with the labels of `TILE_LABELS`."""
    items = "\n".join(
        f'<li><span class="value">{html.escape(shown_values[key])}</span> '
        f"{html.escape(str(label))}</li>"
        for key, label in TILE_LABELS.items()
    )
    return f'<ul class="figures">\n{items}\n</ul>'


def note_blocks_html(notes: ChartNotes) -> str:
    """The help blocks of a chart as closed `details` elements, one for each block."""
    return "\n".join(
        f"<details><summary>{html.escape(label)}</summary>"
        + "".join(f"<p>{html.escape(text)}</p>" for text in paragraphs)
        + "</details>"
        for label, paragraphs in notes.blocks
    )


def chart_template() -> go.layout.Template:
    """The Plotly template of the page charts: the look of the dashboard charts, in the light theme."""
    colours = theme_colours(False)
    shared = shared_design()
    return charts.streamlit_template(
        colours.page, colours.text, colours.border, shared.font, shared.heading_font
    )


def chart_html(fig: go.Figure, config: dict[str, Any], div_id: str) -> str:
    """A figure as an HTML fragment that reads the shared plotly.js file."""
    return str(
        fig.to_html(
            full_html=False, include_plotlyjs=False, config=config, div_id=div_id
        )
    )


def language_links(code: str) -> str:
    """The links to the pages of the other languages, relative to the page."""
    return " ".join(
        f'<a href="../{other}/" hreflang="{other}" lang="{other}">{name}</a>'
        for other, name in i18n.LANGUAGES.items()
        if other != code
    )


def page(
    code: str,
    events: pd.DataFrame,
    quality: pd.DataFrame | None,
    today: pd.Timestamp,
    data_date: str,
) -> tuple[str, str]:
    """Build the page of one language.

    Args:
        code: The language code of the page.
        events: The published events, as read from `events.parquet`.
        quality: The quality table at the same revision, or None.
        today: The UTC day of the build.
        data_date: The date of the published data, `Published.date`.

    Returns:
        The HTML of the page and the name of the style file of its basemap.

    Raises:
        UserError: No event passes the default filters.
    """
    with i18n.language_of(code):
        prepared = prepare_events(events)
        listed = published_sources(prepared, list(SOURCES))
        filters = default_filters(listed)
        tables = registry_tables(prepared, today, filters, listed)
        shown = tables.shown
        if shown is None:
            raise UserError("No event passes the default filters: no page to build")
        inputs = timeline_inputs(filters.days, tables.stops)
        weekly = inputs.weekly
        theme = page_theme(False)
        config = charts.chart_config()
        timeline = charts.timeline_chart(
            shown.timeline,
            theme,
            weekly,
            inputs.marks,
            data_date,
            shown.first_day,
        )
        notes = shown_timeline_notes(
            shown, tables.stops, weekly, data_date, data_page=False
        )
        template = chart_template()
        timeline.update_layout(template=template)
        note_blocks = note_blocks_html(notes)
        where_map = map_inputs(shown, coordinate_coverage(shown.listed), False, code)
        base = where_map.base
        where = html.escape(i18n.gettext("Where"))
        if where_map.none_note is not None:
            map_section = (
                f"<section><h2>{where}</h2>\n"
                f"<p>{html.escape(where_map.none_note)}</p></section>"
            )
        else:
            style_url = f"{SITE_URL}{STATIC_FOLDER}/{base.style_file}"
            points = charts.points_map(
                where_map.located, shown.in_domain, theme, style_url, base.number_font
            )
            credit = " ".join(
                f'<a href="{html.escape(link.url)}">{html.escape(link.text)}</a>'
                for link in base.credit
            )
            points.update_layout(template=template)
            map_section = (
                f"<section><h2>{where}</h2>\n"
                f"{chart_html(points, config, 'points-map')}\n"
                f"<p>{credit}</p>\n"
                f"<p>{html.escape(where_map.approximate)}</p>\n"
                f"{note_blocks_html(where_map.notes)}</section>"
            )
        title = SITE_NAME
        description = i18n.gettext(
            "Incidents of hybrid activity against European states, from public "
            "sources, on a timeline and a map."
        )
        body = f"""<!DOCTYPE html>
<html lang="{code}">
<head>
{head_tags(code, title, description)}
<script src="../{PLOTLY_FILE}" charset="utf-8"></script>
</head>
<body>
<main>
<nav><h1>{html.escape(title)}</h1><span>{language_links(code)}</span></nav>
<p>{html.escape(description)}</p>
<a class="button" href="{html.escape(DASHBOARD_URL)}">{html.escape(i18n.gettext("Open the dashboard"))}</a>
{figures_list(figure_values(shown))}
<p>{html.escape(refresh_of(quality, len(listed)))}</p>
<section><h2>{html.escape(timeline_title(weekly))}</h2>
{chart_html(timeline, config, "timeline")}
<p>{html.escape(notes.visible)}</p>
{note_blocks}</section>
{map_section}
<footer><p>{html.escape(i18n.gettext("This page is served by GitHub Pages. GitHub keeps the addresses of the visitors in its logs."))}</p></footer>
</main>
</body>
</html>
"""
        return body, base.style_file


def build_site(published: Published, out: Path) -> None:
    """Write the front page of each language, and the files that the pages read.

    Args:
        published: The published data, from `hub.read_exact`. Its date is the
            data date of the timeline.
        out: The site folder, created when it does not exist.

    Raises:
        UserError: A language other than the default has no compiled catalogue,
            or no event passes the default filters.
    """
    missing = [code for code in i18n.LANGUAGES if not i18n.has_catalogue(code)]
    if missing:
        raise UserError(
            f"No compiled catalogue for {', '.join(missing)}: the page would show "
            "English text. Run `pybabel compile -d src/tracker/locales`."
        )
    day = clock.utc_today()
    styles: set[str] = set()
    for code in i18n.LANGUAGES:
        text, style = page(
            code, published.events, published.quality, day, published.date
        )
        styles.add(style)
        path = out / code / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (out / STATIC_FOLDER).mkdir(parents=True, exist_ok=True)
    for style in styles:
        shutil.copy(STATIC_DIR / style, out / STATIC_FOLDER / style)
    (out / PLOTLY_FILE).write_text(get_plotlyjs(), encoding="utf-8")
    shutil.copy(PREVIEW_SOURCE, out / PREVIEW_FILE)
    (out / STYLE_FILE).write_text(style_sheet(), encoding="utf-8")
    copy_fonts(out)
    (out / "index.html").write_text(root_page(), encoding="utf-8")
    logger.info("Wrote %d pages to %s", len(i18n.LANGUAGES), out)


def copy_fonts(out: Path) -> None:
    """Copy the font file of the page and its licence file to the site, so that no visitor loads a font from another host."""
    folder = out / FONTS_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    name = PurePosixPath(body_face().url).name
    licence = f"OFL-{name.split('-')[0]}.txt"
    for file in (name, licence):
        shutil.copy(STATIC_DIR / "fonts" / file, folder / file)


def root_page() -> str:
    """The page at the root of the site: a redirect to the English page."""
    first = i18n.DEFAULT_LANGUAGE
    return (
        f'<!DOCTYPE html>\n<html lang="{first}"><head><meta charset="utf-8">'
        f'<meta http-equiv="refresh" content="0; url={first}/">'
        f"<title>{html.escape(SITE_NAME)}</title></head>"
        f'<body><a href="{first}/">{html.escape(SITE_NAME)}</a></body></html>\n'
    )
