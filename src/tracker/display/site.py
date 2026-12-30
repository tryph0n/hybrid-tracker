"""The static front page: one HTML page per language, built from the published tables.

The page is a second front end on the same core as the dashboard. It takes the
tables of the default filters (`views.default_filters`), the four headline
figures (`texts.figure_values`), the five newest incidents (`views.latest_lines`),
the timeline with its table and the points map with its link from the same
functions as the pages of the
dashboard, and writes them as Plotly HTML.
It has no Streamlit code and imports nothing from `src/app/`, so it runs where Streamlit is
not installed. The page shows the state of the last data run, not live data.

The site folder holds `index.html` (a redirect to the English page), `<language>/index.html`,
`<language>/privacy/index.html` (the Data and privacy text, with the theme script only),
the script `plotly.min.js`, the preview image `preview.png`, the style sheet `site.css` that every page loads,
`fonts/` with the font file and its licence, the logo `logo.svg`, the theme script `theme.js`, and
`static/` with the light and the dark style file of the basemap of each language, which the map reads
from the site. Each chart holds its light and its dark figure (see `site_charts`).
"""

import hashlib
import html
import json
import logging
import shutil
from pathlib import Path, PurePosixPath
from string import Template
from urllib.parse import urlencode

import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs

from tracker import clock
from tracker.addresses import (
    DASHBOARD_URL,
    LANGUAGE_PARAM,
    LAYER_PARAM,
    SITE_URL,
    WAKE_PATH,
    WHERE_PARAM,
)
from tracker.display import charts, i18n, layers
from tracker.display.chart_tables import timeline_table
from tracker.display.colours import blend, rgba
from tracker.display.design import (
    CAPTION_OPACITY,
    CHIP_TINT,
    CONTENT_WIDTH,
    PRIMARY_TINT,
    VEIL_OPACITY,
    WHITE,
    FontFace,
    page_theme,
    shared_design,
    theme_colours,
)
from tracker.display.hub import Published
from tracker.display.labels import FIELD_LABELS, SOURCE_NAMES
from tracker.display.pages import (
    ABOUT_PATH,
    ABOUT_TITLE,
    AUTHORITY_LABEL,
    COUNTRIES_PATH,
    CREDITS_PATH,
    CREDITS_TITLE,
    DATA_PATH,
    DATA_TITLE,
    DOCUMENTATION_LABEL,
    ERROR_LABEL,
    INCIDENTS_PATH,
    LIST_ALL_LABEL,
    MAP_ANCHOR,
    MAP_PATH,
    PRIVACY_DESCRIPTION,
    PRIVACY_PATH,
    PRIVACY_TITLE,
    PROJECT_SENTENCE,
    RANK_COUNTRIES_LABEL,
    SOURCE_LABEL,
    VS_PRIOR_LABEL,
    WARNING,
)
from tracker.display.privacy import paragraph_html, privacy_sections
from tracker.display.site_charts import (
    THEME_CONTROL_ID,
    THEME_FILE,
    THEME_SCRIPT,
    chart_html,
    map_gestures_html,
    table_html,
)
from tracker.display.steps import map_inputs, timeline_inputs
from tracker.display.texts import (
    LICENCE_LINE,
    SITE_NAME,
    TILE_LABELS,
    ChartNotes,
    covered_sources,
    figure_values,
    last_30_change,
    last_30_sources,
    latest_caption,
    latest_heading,
    map_count_line,
    points_map_alt,
    refresh_of,
    shown_timeline_notes,
    sideways_note,
    timeline_alt,
    timeline_table_alt,
    timeline_table_label,
    timeline_table_note,
    timeline_title,
)
from tracker.display.views import (
    APPROXIMATE_MARK,
    Shown,
    coordinate_coverage,
    date_texts,
    default_filters,
    field_text,
    latest_lines,
    prepare_events,
    published_sources,
    registry_tables,
    source_links,
)
from tracker.errors import UserError
from tracker.paths import STATIC_DIR
from tracker.schema import COARSE_PRECISIONS
from tracker.sources import (
    DOCUMENTATION_URL,
    ERROR_FORM_URL,
    REPOSITORY_URL,
    SOURCES,
)

logger = logging.getLogger(__name__)

WEB_SCHEMES = ("http://", "https://")
"""The start of a URL that the page links: any other value from the data shows as text."""

STYLE_FILE = "site.css"
"""The name of the style sheet at the root of the site, read by each page."""

PLOTLY_FILE = "plotly.min.js"
"""The name of the plotly.js file at the root of the site, read by each page."""

CHART_BUTTONS_REMOVED = ["sendChartToCloud", "select2d", "lasso2d"]
"""The buttons of the chart bars that the front page does not show, by their plotly.js names.

`sendChartToCloud` uploads the chart to Plotly Cloud, a service that the Data and
privacy page does not name. `select2d` and `lasso2d` draw a selection, which the page
does not use and which has no keyboard form. The dashboard needs no such list:
Streamlit does not show these buttons on its charts.
"""

STATIC_FOLDER = "static"
"""The folder of the site that holds the style file of the basemap."""

FONTS_FOLDER = "fonts"
"""The folder of the site that holds the font file and its licence file. It is not
`static/`, which holds only the style files of the basemap."""

MODES = {"light": False, "dark": True}
"""The themes of the page, by the names of the figures of a chart, with the `dark` flag of each."""

LOGO_FILE = "logo.svg"
"""The name of the logo at the root of the site, the same file as the logo of the dashboard."""

PREVIEW_FILE = "preview.png"
"""The name of the preview image at the root of the site."""

PREVIEW_SOURCE = STATIC_DIR / PREVIEW_FILE
"""The preview image kept in the repository, under 300 KB, drawn by `scripts/make_preview.py`."""

PREVIEW_SIZE = (1200, 630)
"""The width and the height of the preview image in pixels: the script draws it and the pages declare it at this size."""

OG_LOCALES = {"en": "en_GB", "fr": "fr_FR"}
"""The Open Graph locale of each language of the site, as language_TERRITORY."""

STYLE = Template(
    """@font-face{font-family:$face;src:url($font_file) format("woff2");\
font-weight:$weight;font-style:$style;font-display:swap}
:root{color-scheme:light dark;$light}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){$dark}}
:root[data-theme="light"]{color-scheme:light}
:root[data-theme="dark"]{color-scheme:dark;$dark}
body{font-family:$font;line-height:1.5;margin:0;\
color:var(--text);background:var(--page)}
h1,h2,h3,h4,h5,h6{font-family:$heading_font}
$headings
main{max-width:${width}px;margin:0 auto;padding:1rem}
a{color:var(--link)}
a:focus-visible,button:focus-visible,select:focus-visible,\
.table-scroll:focus-visible,div.js-plotly-plot .plotly .modebar-btn:focus-visible{\
outline:2px solid var(--link);outline-offset:2px}
.band{background:var(--band)}
.band>div{display:flex;flex-wrap:wrap;gap:.5rem;justify-content:space-between;align-items:center;\
max-width:${width}px;margin:0 auto;padding:.5rem 1rem}
.band img{display:block;height:2.5rem;width:auto}
.settings{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem}
.theme-control{display:none;align-items:center;gap:.5rem;color:var(--text)}
:root[data-theme-script] .theme-control{display:flex}
.theme-control select{font:inherit;padding:.25rem .5rem;border-radius:.25rem;\
color:var(--text);background:var(--band);border:1px solid var(--border)}
.languages{display:flex;align-items:center;gap:.5rem}
.languages a,.languages .current{padding:.25rem .5rem;border-radius:.25rem}
.languages .current{color:var(--accent);background:var(--tint);font-weight:600}
.caption{color:var(--caption)}
.chip{padding:.125rem .5rem;border-radius:.25rem;color:var(--text);\
background:var(--chip)}
.footer-links{display:flex;flex-wrap:wrap;gap:1rem;margin:0;padding:0;list-style:none}
section,.figures li{border:1px solid var(--border);border-radius:.5rem;\
padding:.75rem;margin:1rem 0}
.figures{display:flex;flex-wrap:wrap;gap:1rem;margin:1rem 0;padding:0;list-style:none}
.figures li{flex:1 1 10rem;margin:0}
@media (max-width:48rem){.figures{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}\
h1.front-title{position:absolute;width:1px;height:1px;margin:-1px;padding:0;border:0;\
overflow:hidden;clip-path:inset(50%);white-space:nowrap}}
section.latest-block{border:0;padding:0}
.figures .label,.figures .value,.figures .line{display:block}
.figures .value{font-size:$metric_size;font-weight:600}
.latest{margin:0;padding:0;list-style:none}
.latest li{padding:.5rem 0;border-top:1px solid var(--border);overflow-wrap:anywhere}
.latest li:first-child{border-top:0}
.latest .title{font-weight:600}
div.js-plotly-plot .plotly .maplibregl-cooperative-gesture-screen{background:var(--veil)}
div.js-plotly-plot .plotly .maplibregl-mobile-message{\
font-family:$font;padding:0 .5rem;text-align:center;text-wrap:balance}
.button{display:inline-block;margin:.5rem 0;padding:.5rem 1rem;border-radius:.5rem;\
background:var(--primary);color:var(--button-text);text-decoration:none}
summary{cursor:pointer}
.scroll-hint{display:none}
@media (max-width:48rem){.scroll-hint{display:block}}
.table-scroll{overflow:auto;max-height:min(24rem,70vh);border:1px solid var(--border);border-radius:.25rem}
table{border-collapse:separate;border-spacing:0;width:100%}
th,td{padding:.25rem .75rem;border-bottom:1px solid var(--border);text-align:right;\
white-space:nowrap;font-variant-numeric:tabular-nums}
thead th{position:sticky;top:0;z-index:2;background:var(--band)}
tbody th{position:sticky;left:0;background:var(--page);text-align:left;font-weight:600}
thead th:first-child{left:0;z-index:3;text-align:left}
footer{margin-top:2rem;font-size:.875rem}
"""
)
"""The style sheet of the site, with the design values of `.streamlit/config.toml` filled in by `style_sheet`.

The rules of the hint of the map (`maplibregl-...`) name the classes of Plotly too,
because plotly.js adds its rules after this sheet. With one class, the veil of MapLibre
would win, which is too light for 4.5:1 over the light land, and so would the font and
the zero padding that Plotly gives to each `div` of a chart. The hint is centred, because
the French one takes two lines on a narrow phone, of about the same length (`balance`).
"""


def colour_variables(dark: bool) -> str:
    """The custom properties of one theme.

    They are the colours of the config, the white of the button text, and five
    colours that the config has no key for: the accent text (the primary colour
    in light, the link colour in dark, because the dark primary is under 4.5:1
    as text), the solid mixes of the tint, the caption and the chip, and the
    veil behind the hint of the map, which is dark in both themes.
    """
    colours = theme_colours(dark)
    values = {
        "page": colours.page,
        "text": colours.text,
        "border": colours.border,
        "primary": colours.primary,
        "link": colours.link,
        "button-text": WHITE,
        "band": colours.sidebar,
        "accent": colours.link if dark else colours.primary,
        "tint": blend(colours.primary, colours.sidebar, PRIMARY_TINT),
        "caption": blend(colours.text, colours.page, CAPTION_OPACITY),
        "chip": blend(colours.text, colours.page, CHIP_TINT),
        "veil": rgba(colours.page if dark else colours.text, VEIL_OPACITY),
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

    The light colours are the base. The theme script sets `data-theme` on
    `<html>` to `light` or `dark` when the visitor has chosen one, and sets
    nothing for System. A chosen theme gives its own colours and its own
    `color-scheme`, whatever the system setting. With no attribute (System, or
    no script), the dark colours apply under `prefers-color-scheme: dark`, and
    `color-scheme` is `light dark`, so the page follows the system setting.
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


def preview_tags() -> dict[str, str]:
    """The Open Graph tags of the preview image, name to value, the same on each page of the site and of the documentation.

    The size lets a service lay out the preview before it has the image. The
    alternative text says what the image shows, in the language of the page.
    """
    width, height = PREVIEW_SIZE
    shows = i18n.gettext(
        "Map of Europe with coloured dots: each colour is a kind of hybrid incident"
    )
    return {
        "og:image": preview_url(),
        "og:image:width": str(width),
        "og:image:height": str(height),
        "og:image:alt": shows,
    }


def root_of(folder: str) -> str:
    """The relative path from a page of the language folder to the root of the site.

    Args:
        folder: The folder of the page inside the language folder, "" for the front page.
    """
    return "../" * (1 + folder.count("/"))


def page_url(code: str, folder: str = "") -> str:
    """The absolute address of a page of a language: the front page, or the page in `folder`."""
    return f"{SITE_URL}{code}/{folder}"


def link_preview(code: str, title: str, description: str, url: str) -> str:
    """The tags that a link preview of a page reads, one on each line.

    Args:
        code: The language code of the page.
        title: The title of the page.
        description: The description of the page, one sentence.
        url: The absolute address of the page.
    """
    tags = {
        "og:title": title,
        "og:description": description,
        "og:url": url,
        **preview_tags(),
        "og:type": "website",
        "og:locale": OG_LOCALES[code],
    }
    meta = "\n".join(
        f'<meta property="{name}" content="{html.escape(value, quote=True)}">'
        for name, value in tags.items()
    )
    return (
        f"{meta}\n"
        '<meta name="twitter:card" content="summary_large_image">\n'
        f'<meta name="description" content="{html.escape(description, quote=True)}">'
    )


def head_tags(code: str, title: str, description: str, folder: str = "") -> str:
    """The head of a page, with the tags that a link preview reads first.

    Args:
        code: The language code of the page.
        title: The title of the page.
        description: The description of the page, one sentence.
        folder: The folder of the page inside the language folder, "" for the front page.
    """
    return (
        '<meta charset="utf-8">\n'
        f"{link_preview(code, title, description, page_url(code, folder))}\n"
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n"
        f'<link rel="stylesheet" href="{root_of(folder)}{STYLE_FILE}">'
    )


def wake_script() -> str:
    """The script that starts the dashboard while the visitor reads: one request, no wait for the answer, no error shown.

    The request is `no-cors`, so its answer is opaque, which is enough: any HTTP
    request to the sleeping service starts it. The path is the health path, not
    `/robots.txt`, which Render answers itself without starting the service.
    """
    url = json.dumps(f"{DASHBOARD_URL}/{WAKE_PATH}")
    return (
        f'fetch({url}, {{mode: "no-cors", cache: "no-store"}}).catch(function () {{}});'
    )


def dashboard_url(path: str, *, anchor: str | None = None, **params: str) -> str:
    """The address of a page of the dashboard, in the language of the page.

    The dashboard takes its language from the address first, so a reader of the
    French page does not land on an English dashboard because of the browser.

    Args:
        path: The path of the page.
        anchor: The anchor of a card of the page that the link ends on, or None.
        **params: Parameters to add to the address. Only the links to the map
            use them: the place (`WHERE_PARAM`) and the layer (`LAYER_PARAM`).
    """
    query = urlencode({LANGUAGE_PARAM: i18n.current_language(), **params})
    end = f"#{anchor}" if anchor else ""
    return f"{DASHBOARD_URL}/{path}?{query}{end}"


def dashboard_link(
    path: str, label: str, *, anchor: str | None = None, **params: str
) -> str:
    """A link to a page of the dashboard, in the language of the page; see `dashboard_url`."""
    url = dashboard_url(path, anchor=anchor, **params)
    return f'<a href="{html.escape(url)}">{html.escape(label)}</a>'


def layers_line() -> str:
    """The line above the map: one link for each layer of the dashboard map, each opening the map with its layer on."""
    links = ", ".join(
        dashboard_link(
            MAP_PATH,
            str(layer.link_text),
            anchor=MAP_ANCHOR,
            **{LAYER_PARAM: layer.name},
        )
        for layer in layers.LAYERS
    )
    before, _, after = html.escape(
        i18n.gettext("Also on the dashboard map: %(links)s", links="\0")
    ).partition("\0")
    return f"{before}{links}{after}"


def tile_lines(shown: Shown) -> dict[str, str]:
    """The line under the value of each figure, by the key of `TILE_LABELS`, as the Overview has it.

    The caption colour is not drawn on the chip, so the change is in the text
    colour and the base period outside the chip. "By an authority" is plain
    text, because the links of the figures carry no filter, so its link would open all the
    incidents.
    """
    change = last_30_change(shown)
    sign = "+" if shown.last_30 > shown.previous_30 else ""
    counted = last_30_sources(shown.no_delay_sources, shown.delayed_names)
    joiner = "," if shown.no_delay_sources else "."
    counted_html = (
        f' <span class="caption">{html.escape(counted)}</span>' if counted else ""
    )
    return {
        "Incidents": dashboard_link(INCIDENTS_PATH, str(LIST_ALL_LABEL)),
        "Last 30 days": (
            f'<span class="chip">{html.escape(sign + change)}</span> '
            f'<span class="caption">{html.escape(str(VS_PRIOR_LABEL))}'
            f"{joiner if counted else ''}</span>"
            f"{counted_html}"
        ),
        "Countries": dashboard_link(COUNTRIES_PATH, str(RANK_COUNTRIES_LABEL)),
        "Officially attributed": (
            f'<span class="caption">{html.escape(str(AUTHORITY_LABEL))}</span>'
        ),
    }


def figures_list(shown: Shown) -> str:
    """The headline figures as tiles, in the order and with the labels of `TILE_LABELS`."""
    values = figure_values(shown)
    lines = tile_lines(shown)
    items = "\n".join(
        f'<li><span class="label">{html.escape(str(label))}</span> '
        f'<span class="value">{html.escape(values[key])}</span> '
        f'<span class="line">{lines[key]}</span></li>'
        for key, label in TILE_LABELS.items()
    )
    return f'<ul class="figures">\n{items}\n</ul>'


def source_link_html(name: str, url: object) -> str:
    """The short name of a source, linked to its record when the URL is a web address.

    The URL comes from the data of the source, which no check limits to web
    addresses, so any other value (`javascript:` included) gives the name as plain text.
    """
    text = html.escape(SOURCE_NAMES[name])
    if isinstance(url, str) and url.startswith(WEB_SCHEMES):
        return f'<a href="{html.escape(url)}">{text}</a>'
    return text


LINE_SEPARATOR = " · "
"""The text between two parts of the line of an incident, so that the words of two parts do not run together."""


def latest_item_html(line: pd.Series, date: str, sources: list[str]) -> str:
    """One item of the newest incidents, in the order of the Overview block, then the status and the sources.

    Args:
        line: The incident line.
        date: The text of its date, from `date_texts`.
        sources: The HTML of each source of the incident, from `source_link_html`.
    """
    parts = [
        f'<span class="{css}">{html.escape(field_text(line[column]))}</span>'
        for css, column in (
            ("countries", "country_names"),
            ("domain", "domain_label"),
        )
        if field_text(line[column])
    ]
    stamp = html.escape(date.removesuffix(APPROXIMATE_MARK))
    status_label = html.escape(str(FIELD_LABELS["event_status"]))
    source_label = html.escape(str(FIELD_LABELS["source"]))
    parts.append(
        f'<span class="caption">{status_label}</span> '
        f'<span class="status">{html.escape(line["status_label"])}</span>'
    )
    parts.append(
        f'<span class="caption">{source_label}</span> '
        f'<span class="sources">{", ".join(sources)}</span>'
    )
    return (
        f'<li><time datetime="{stamp}">{html.escape(date)}</time> '
        f'<span class="title" lang="en">{html.escape(field_text(line["title"]))}</span><br>'
        f"{LINE_SEPARATOR.join(parts)}</li>"
    )


def latest_html(shown: Shown) -> str:
    """The section of the newest incidents: the lines of the Overview block, with their sources.

    Each item names each source of the incident once, in the source order, linked
    to its record. The title is the text of the source, whatever the page language.
    """
    latest = latest_lines(shown)
    links = source_links(shown.listed, shown.link_sources)
    dates = date_texts(latest["date"], latest["date_precision"])
    items = []
    for date, (_, line) in zip(dates, latest.iterrows(), strict=True):
        cluster = line["cluster_id"]
        sources = [
            source_link_html(name, links[name][cluster])
            for name in shown.link_sources
            if cluster in links[name]
        ]
        items.append(latest_item_html(line, date, sources))
    listing = "\n".join(items)
    rough_dates = bool(latest["date_precision"].isin(COARSE_PRECISIONS).any())
    return (
        f'<section class="latest-block"><h2>{html.escape(latest_heading())}</h2>\n'
        f'<ol class="latest">\n{listing}\n</ol>\n'
        f'<p class="caption">{html.escape(latest_caption(len(latest), rough_dates))}</p></section>'
    )


def note_blocks_html(notes: ChartNotes) -> str:
    """The help blocks of a chart as closed `details` elements, one for each block."""
    return "\n".join(
        f"<details><summary>{html.escape(label)}</summary>"
        + "".join(f"<p>{html.escape(text)}</p>" for text in paragraphs)
        + "</details>"
        for label, paragraphs in notes.blocks
    )


def chart_template(dark: bool) -> go.layout.Template:
    """The Plotly template of the page charts: the look of the dashboard charts, in one theme."""
    colours = theme_colours(dark)
    shared = shared_design()
    return charts.streamlit_template(
        colours.page, colours.text, colours.border, shared.font, shared.heading_font
    )


def language_switch(code: str, folder: str = "") -> str:
    """The language switch: the current language as marked text, the others as links to the same page, relative to the page."""
    items = [
        '<span class="current" aria-current="true">' + other.upper() + "</span>"
        if other == code
        else f'<a href="{root_of(folder)}{other}/{folder}" hreflang="{other}" lang="{other}">{other.upper()}</a>'
        for other in i18n.LANGUAGES
    ]
    return '<span aria-hidden="true">|</span>'.join(items)


def theme_control() -> str:
    """The control of the theme: a label and a list of System, Light and Dark, in the language of the session.

    The style sheet shows it only when the theme script has run, because the
    control cannot work without the script. The script keeps it in step with the
    choice and calls `chooseTheme` on a change. The line after the list shows the
    stored choice as soon as all the options are there; it does nothing when the
    theme script did not run. `autocomplete="off"` stops the browser from restoring
    an old value of the control after a back or forward navigation, which would show
    a choice that is no longer the stored one.
    """
    options = "".join(
        f'<option value="{value}">{html.escape(label)}</option>'
        for value, label in (
            ("system", i18n.gettext("System")),
            ("light", i18n.gettext("Light")),
            ("dark", i18n.gettext("Dark")),
        )
    )
    return (
        '<div class="theme-control">'
        f'<label for="{THEME_CONTROL_ID}">{html.escape(i18n.gettext("Theme"))}</label>'
        f'<select id="{THEME_CONTROL_ID}" autocomplete="off">{options}</select>'
        "<script>if (window.showTheme) showTheme();</script></div>"
    )


def band_html(code: str, title: str, folder: str = "") -> str:
    """The band at the top of a page: the logo, the control of the theme and the language switch.

    Args:
        code: The language code of the page.
        title: The alternative text of the logo.
        folder: The folder of the page inside the language folder, "" for the front page.
    """
    return (
        '<header class="band"><div>\n'
        f'<a href="{root_of(folder)}{code}/">'
        f'<img src="{root_of(folder)}{LOGO_FILE}" alt="{html.escape(title)}"></a>\n'
        f'<div class="settings">{theme_control()}\n'
        f'<nav class="languages">{language_switch(code, folder)}</nav></div>\n'
        "</div></header>"
    )


def footer_html(code: str, folder: str = "") -> str:
    """The footer: the links of the dashboard footer, the link to the Data and privacy page and the licence line.

    Args:
        code: The language code of the page.
        folder: The folder of the page inside the language folder, "" for the front page.
    """
    privacy = f"{root_of(folder)}{code}/{PRIVACY_PATH}/"
    links = [
        dashboard_link(DATA_PATH, str(DATA_TITLE)),
        dashboard_link(CREDITS_PATH, str(CREDITS_TITLE)),
        dashboard_link(ABOUT_PATH, str(ABOUT_TITLE)),
        f'<a href="{html.escape(privacy)}">{html.escape(str(PRIVACY_TITLE))}</a>',
        *(
            f'<a href="{html.escape(url)}">{html.escape(str(label))}</a>'
            for url, label in [
                (ERROR_FORM_URL, ERROR_LABEL),
                (REPOSITORY_URL, SOURCE_LABEL),
                (DOCUMENTATION_URL, DOCUMENTATION_LABEL),
            ]
        ),
    ]
    items = "\n".join(f"<li>{link}</li>" for link in links)
    return (
        f'<footer><ul class="footer-links">\n{items}\n</ul>\n'
        f"<p>{html.escape(str(LICENCE_LINE))}</p></footer>"
    )


def page(
    code: str,
    events: pd.DataFrame,
    quality: pd.DataFrame | None,
    today: pd.Timestamp,
    data_date: str,
) -> tuple[str, list[str]]:
    """Build the page of one language.

    Args:
        code: The language code of the page.
        events: The published events, as read from `events.parquet`.
        quality: The quality table at the same revision, or None.
        today: The UTC day of the build.
        data_date: The date of the published data, `Published.date`.

    Returns:
        The HTML of the page and the names of the style files of its basemap,
        one for each theme.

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
        config = {
            **charts.chart_config(),
            "modeBarButtonsToRemove": CHART_BUTTONS_REMOVED,
        }
        timelines = {}
        for name, dark in MODES.items():
            timelines[name] = charts.timeline_chart(
                shown.timeline,
                page_theme(dark),
                weekly,
                inputs.marks,
                data_date,
                shown.first_day,
            )
            timelines[name].update_layout(
                template=chart_template(dark), uirevision=name
            )
        notes = shown_timeline_notes(
            shown, tables.stops, weekly, data_date, data_page=False
        )
        note_blocks = note_blocks_html(notes)
        timeline_details = table_html(
            timeline_table(shown.timeline, weekly, list(page_theme(False).colors)),
            timeline_table_label(weekly),
            timeline_table_alt(weekly),
            timeline_table_note(weekly),
            sideways_note(),
        )
        coverage = coordinate_coverage(shown.listed)
        where_maps = {
            name: map_inputs(shown, coverage, dark, code, data_page=False)
            for name, dark in MODES.items()
        }
        where_map = where_maps["light"]
        base = where_map.base
        where = html.escape(i18n.gettext("Where"))
        if where_map.none_note is not None:
            map_section = (
                f"<section><h2>{where}</h2>\n"
                f"<p>{html.escape(where_map.none_note)}</p></section>"
            )
        else:
            points = {}
            for name, dark in MODES.items():
                chosen = where_maps[name].base
                points[name] = charts.points_map(
                    where_map.located,
                    shown.in_domain,
                    page_theme(dark),
                    f"{SITE_URL}{STATIC_FOLDER}/{chosen.style_file}",
                    chosen.number_font,
                )
                points[name].update_layout(
                    template=chart_template(dark), uirevision=name
                )
            credit = " ".join(
                f'<a href="{html.escape(link.url)}">{html.escape(link.text)}</a>'
                for link in base.credit
            )
            count_line = map_count_line(
                len(where_map.located),
                len(shown.lines),
                [SOURCE_NAMES[name] for name in coverage.sources_with],
            )
            map_link = dashboard_link(
                INCIDENTS_PATH,
                i18n.gettext("List the incidents on the map"),
                **{WHERE_PARAM: "located"},
            )
            map_id = "points-map"
            map_section = (
                f"<section><h2>{where}</h2>\n"
                f"<p>{html.escape(count_line)}</p>\n"
                f"<p>{layers_line()}</p>\n"
                f"{chart_html(points, config, map_id, points_map_alt())}\n"
                f"{map_gestures_html(map_id, i18n.gettext('Use two fingers to move the map'))}\n"
                f"<p>{map_link}</p>\n"
                f"<p>{credit}</p>\n"
                f"<p>{html.escape(where_map.approximate)}</p>\n"
                f"{note_blocks_html(where_map.notes)}</section>"
            )
        title = SITE_NAME
        description = str(PROJECT_SENTENCE)
        body = f"""<!DOCTYPE html>
<html lang="{code}">
<head>
{head_tags(code, title, description)}
<script src="../{THEME_FILE}"></script>
<script>{wake_script()}</script>
</head>
<body>
{band_html(code, title)}
<main>
<h1 class="front-title">{html.escape(title)}</h1>
<p>{html.escape(f"{description} {WARNING}")}</p>
<a class="button" href="{html.escape(dashboard_url(""))}">{html.escape(i18n.gettext("Open the dashboard"))}</a>
<p>{html.escape(i18n.gettext("The dashboard can take about one minute to open."))}</p>
<p>{html.escape(i18n.gettext("This page is a summary. Only the dashboard has the filters, the table of incidents with its search and its detail panel, the pages by country and by actor, and the CSV downloads."))}</p>
{figures_list(shown)}
<p>{html.escape(refresh_of(quality, len(listed), covered_sources(listed)))}</p>
{latest_html(shown)}
<script src="../{PLOTLY_FILE}" charset="utf-8"></script>
<section><h2>{html.escape(timeline_title(weekly))}</h2>
{chart_html(timelines, config, "timeline", timeline_alt(weekly))}
{timeline_details}
<p>{html.escape(notes.visible)}</p>
{note_blocks}</section>
{map_section}
{footer_html(code)}
</main>
</body>
</html>
"""
        return body, [where_maps[name].base.style_file for name in MODES]


def privacy_page(code: str) -> str:
    """The Data and privacy page of a language, with the band, the style and the footer of the front page.

    The page loads the theme script and no other script: it must not send the wake
    request, because a reader of the text has not asked for the dashboard. It has
    no chart, so the theme script draws nothing there.
    """
    with i18n.language_of(code):
        title = str(PRIVACY_TITLE)
        folder = f"{PRIVACY_PATH}/"
        description = str(PRIVACY_DESCRIPTION)
        sections = "\n".join(
            f"<section><h2>{html.escape(section.title)}</h2>\n"
            + "\n".join(paragraph_html(item) for item in section.paragraphs)
            + "</section>"
            for section in privacy_sections()
        )
        return f"""<!DOCTYPE html>
<html lang="{code}">
<head>
{head_tags(code, title, description, folder)}
<script src="{root_of(folder)}{THEME_FILE}"></script>
</head>
<body>
{band_html(code, SITE_NAME, folder)}
<main>
<h1>{html.escape(title)}</h1>
{sections}
{footer_html(code, folder)}
</main>
</body>
</html>
"""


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
        text, files = page(
            code, published.events, published.quality, day, published.date
        )
        styles.update(files)
        path = out / code / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        privacy = out / code / PRIVACY_PATH / "index.html"
        privacy.parent.mkdir(parents=True, exist_ok=True)
        privacy.write_text(privacy_page(code), encoding="utf-8")
    (out / STATIC_FOLDER).mkdir(parents=True, exist_ok=True)
    for style in styles:
        shutil.copy(STATIC_DIR / style, out / STATIC_FOLDER / style)
    (out / PLOTLY_FILE).write_text(get_plotlyjs(), encoding="utf-8")
    shutil.copy(PREVIEW_SOURCE, out / PREVIEW_FILE)
    shutil.copy(STATIC_DIR / LOGO_FILE, out / LOGO_FILE)
    (out / STYLE_FILE).write_text(style_sheet(), encoding="utf-8")
    (out / THEME_FILE).write_text(THEME_SCRIPT, encoding="utf-8")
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
    """The page at the root of the site: a redirect to the English page.

    A person shares the address of the root, and a service that reads a link does
    not always follow the redirect, so the page has its own link preview.
    """
    first = i18n.DEFAULT_LANGUAGE
    with i18n.language_of(first):
        preview = link_preview(first, SITE_NAME, str(PROJECT_SENTENCE), SITE_URL)
    return (
        f'<!DOCTYPE html>\n<html lang="{first}"><head><meta charset="utf-8">\n{preview}\n'
        f'<meta http-equiv="refresh" content="0; url={first}/">'
        f"<title>{html.escape(SITE_NAME)}</title></head>"
        f'<body><a href="{first}/">{html.escape(SITE_NAME)}</a></body></html>\n'
    )
