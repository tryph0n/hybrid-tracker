"""The static front page: the files that the build writes and what each page holds."""

import html
import json
import re
import struct
import subprocess
import sys
import tomllib
from pathlib import PurePosixPath
from types import SimpleNamespace

import pandas as pd
import pytest
from colour_helpers import config_colours
from conftest import ROOT, build_from, read_all_events
from figure_helpers import decoded
from PIL import Image

from tracker import clock
from tracker.addresses import DASHBOARD_URL, PRIVACY_CONTACT, SITE_URL
from tracker.display import charts, i18n, layers, site
from tracker.display.design import theme_colours
from tracker.display.labels import LIGHT_PALETTE
from tracker.display.pages import INCIDENTS_PATH, MAP_PATH, PROJECT_SENTENCE, WARNING
from tracker.display.site_charts import THEME_CONTROL_ID, table_html
from tracker.display.texts import (
    latest_caption,
    latest_heading,
    map_notes,
    points_map_alt,
    timeline_alt,
)
from tracker.errors import UserError
from tracker.paths import STATIC_DIR
from tracker.sources import DOCUMENTATION_URL, ERROR_FORM_URL, REPOSITORY_URL

HEAD_LIMIT = 300_000
"""WhatsApp reads only the first 300 KB of a page."""


@pytest.fixture(autouse=True)
def compiled_french(labels_catalogue):
    """Give each build a compiled French catalogue, as the Pages job does."""


@pytest.fixture
def built(sample_data_dir, tmp_path):
    """The site built from the sample events of the open sources."""
    return build_from(read_all_events(), tmp_path)


def test_the_build_writes_a_page_for_each_language_and_the_files_that_they_read(
    built,
):
    assert {path.relative_to(built).as_posix() for path in built.rglob("*.*")} >= {
        "index.html",
        "en/index.html",
        "fr/index.html",
        "plotly.min.js",
        "site.css",
        "theme.js",
    }
    assert "url=en/" in (built / "index.html").read_text(encoding="utf-8")
    assert [path.suffix for path in (built / "static").iterdir()] == [".json"] * 4
    for code in ("en", "fr"):
        text = (built / code / "index.html").read_text(encoding="utf-8")
        assert f'<html lang="{code}">' in text
        assert '<script src="../plotly.min.js"' in text


@pytest.mark.parametrize(
    ("folder", "locale"),
    [("", "en_GB"), ("en/", "en_GB"), ("fr/", "fr_FR")],
    ids=["root", "en", "fr"],
)
def test_the_head_tags_of_a_link_preview_come_before_the_end_of_the_head_within_300_kb(
    built, folder, locale
):
    text = (built / folder / "index.html").read_text(encoding="utf-8")
    end = text.index("</head>")
    head = text[:end]

    assert len(head.encode("utf-8")) < HEAD_LIMIT
    for tag in (
        '<meta property="og:title"',
        '<meta property="og:description"',
        f'<meta property="og:url" content="{SITE_URL}{folder}">',
        f'<meta property="og:image" content="{site.preview_url()}">',
        f'<meta property="og:locale" content="{locale}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ):
        assert tag in head


@pytest.mark.parametrize("code", ["en", "fr"])
def test_the_page_shows_the_figures_the_charts_and_the_dashboard_link(built, code):
    text = (built / code / "index.html").read_text(encoding="utf-8")

    assert '<span class="value">' in text
    assert 'id="timeline"' in text
    assert 'id="points-map"' in text
    assert f'<a class="button" href="{DASHBOARD_URL}/?lang={code}">' in text
    assert f'<a href="../{"fr" if code == "en" else "en"}/"' in text


def test_the_timeline_notes_are_the_blocks_of_the_dashboard_and_name_no_missing_page(
    built,
):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")

    assert "<details><summary>How to read the counts</summary>" in text
    assert "An incident counts in each domain" in text
    assert "Data and method" not in text.split("<footer>")[0]


def test_the_map_has_under_it_the_help_on_approximate_dates_and_the_notes_of_the_dashboard(
    built,
):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    under_map = text[text.index('id="points-map"') :]

    assert "A date shows to the precision that the source gives" in under_map
    assert "<details><summary>Markers and legend</summary>" in under_map
    assert (
        "<details><summary>Sources with and without coordinates</summary>" in under_map
    )


@pytest.mark.parametrize("code", ["en", "fr"])
def test_the_line_above_the_map_links_the_dashboard_map_with_each_layer_on_in_the_language_of_the_page(
    built, code
):
    text = (built / code / "index.html").read_text(encoding="utf-8")
    where = text[text.index("<h2>Where</h2>") :]

    with i18n.language_of(code):
        sentence = i18n.gettext("Also on the dashboard map: %(links)s", links="")
        label = str(layers.LAYERS[0].link_text)
    link = (
        f'<a href="{DASHBOARD_URL}/{MAP_PATH}?lang={code}&amp;layer=gnss'
        f'#points-map">{label}</a>'
    )
    assert f"<p>{sentence}{link}</p>" in where
    assert (
        where.index("have a point") < where.index(link) < where.index('id="points-map"')
    )


def test_a_page_with_no_point_on_the_map_says_so_where_the_map_would_be(
    sample_data_dir, tmp_path
):
    events = read_all_events()
    events[["lat", "lon"]] = None

    text = (build_from(events, tmp_path) / "en" / "index.html").read_text(
        encoding="utf-8"
    )

    assert "None of the selected incidents has coordinates. Sources with no" in text
    assert 'id="points-map"' not in text
    assert "have a point on the map" not in text
    assert "where=located" not in text
    assert "layer=" not in text


def test_the_map_reads_its_style_from_the_site(built):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    text = text.replace("\\u002f", "/")
    [style] = [
        path.name for path in (built / "static").iterdir() if "-light-en-" in path.name
    ]

    assert f"{SITE_URL}static/{style}" in text


def test_a_build_with_no_event_in_the_default_filters_fails(sample_data_dir, tmp_path):
    with pytest.raises(UserError):
        build_from(read_all_events().iloc[:0], tmp_path)


def test_a_build_with_no_compiled_french_catalogue_fails_and_writes_no_page(
    sample_data_dir, tmp_path, monkeypatch
):
    empty = tmp_path / "locales"
    empty.mkdir()
    monkeypatch.setattr(i18n, "LOCALES", empty)

    with pytest.raises(UserError, match=r"fr.*pybabel compile"):
        build_from(read_all_events(), tmp_path)

    assert not (tmp_path / "site").exists()


def test_the_build_module_runs_where_streamlit_is_not_installed():
    blocked = "import sys; sys.modules['streamlit'] = None; import tracker.display.site"

    result = subprocess.run(
        [sys.executable, "-c", blocked],
        cwd=ROOT / "src",
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_the_preview_image_is_a_1200_by_630_png_under_300_kb(built):
    data = (built / "preview.png").read_bytes()
    width, height = struct.unpack(">II", data[16:24])

    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert (width, height) == (1200, 630)
    assert len(data) < 300_000


def test_the_preview_image_holds_the_light_band_page_and_text_colours_and_the_colours_of_its_domains():
    with Image.open(site.PREVIEW_SOURCE) as image:
        palette = {
            "#{:02x}{:02x}{:02x}".format(*colour)
            for _, colour in image.convert("RGB").getcolors(maxcolors=1_000_000)
        }

    light = theme_colours(False)
    drawn = {colour for domain, colour in LIGHT_PALETTE.items() if domain != "maritime"}
    wanted = {light.sidebar, light.page, light.text} | drawn
    assert {colour.lower() for colour in wanted} <= palette


def test_the_preview_address_has_a_query_string_that_changes_with_the_image(
    tmp_path, monkeypatch
):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    first.write_bytes(b"one image")
    second.write_bytes(b"another image")

    monkeypatch.setattr(site, "PREVIEW_SOURCE", first)
    before = site.preview_url()
    monkeypatch.setattr(site, "PREVIEW_SOURCE", second)
    after = site.preview_url()

    assert before != after
    assert before.startswith(f"{SITE_URL}preview.png?v=")
    assert after.startswith(f"{SITE_URL}preview.png?v=")


def test_a_page_built_from_a_source_that_starts_inside_a_month_marks_its_first_bar_in_the_chart_and_the_note(
    sample_data_dir, tmp_path
):
    events = read_all_events()
    events = events[events["source"] == "eodi"]

    text = (build_from(events, tmp_path) / "en" / "index.html").read_text(
        encoding="utf-8"
    )

    assert "Counts from 2024-12-23; the period starts inside this bin." in text
    assert "The lighter first bar counts the incidents from 2024-12-23" in text


def test_a_page_built_from_a_source_dated_on_the_first_of_the_month_marks_no_first_bar(
    sample_data_dir, tmp_path
):
    events = read_all_events()
    events = events[events["source"] == "leiden"]

    text = (build_from(events, tmp_path) / "en" / "index.html").read_text(
        encoding="utf-8"
    )

    assert "the period starts inside this bin" not in text
    assert "The lighter first bar" not in text


def test_the_timeline_is_dated_with_the_commit_of_the_data_not_the_day_of_the_build(
    sample_data_dir, tmp_path
):
    built = build_from(read_all_events(), tmp_path, date="2024-12-30")

    text = (built / "en" / "index.html").read_text(encoding="utf-8")

    assert "2024-12-30" in text
    assert clock.utc_today().strftime("%Y-%m-%d") not in text


def test_the_figures_of_the_page_carry_the_streamlit_template_and_not_the_plotly_default(
    sample_data_dir, tmp_path, monkeypatch
):
    figures = []
    original = site.chart_html

    def record(figs, config, div_id, name):
        figures.extend(figs.items())
        return original(figs, config, div_id, name)

    monkeypatch.setattr(site, "chart_html", record)

    text = (build_from(read_all_events(), tmp_path) / "en" / "index.html").read_text(
        encoding="utf-8"
    )

    assert len(figures) == 4 * len(i18n.LANGUAGES)
    for name, fig in figures:
        layout = fig.layout.template.layout
        colours = config_colours(name == "dark")
        assert layout.plot_bgcolor == colours["backgroundColor"]
        assert layout.hoverlabel.bordercolor == colours["borderColor"]
        assert layout.xaxis.gridcolor.startswith("rgba(")
    assert "#E5ECF6" not in text


def test_the_site_holds_the_font_and_its_licence_and_the_style_sheet_loads_the_font_from_the_site(
    built,
):
    css = (built / "site.css").read_text(encoding="utf-8")
    face = site.body_face()
    name = PurePosixPath(face.url).name

    assert (built / "fonts" / name).read_bytes() == (
        STATIC_DIR / "fonts" / name
    ).read_bytes()
    assert (built / "fonts" / "OFL-AtkinsonHyperlegibleNext.txt").is_file()
    assert f"url(fonts/{name})" in css
    assert not re.search(r"https?:|//", css)
    assert css == site.style_sheet()


@pytest.mark.parametrize(
    ("code", "other"), [("en", "fr"), ("fr", "en")], ids=["en", "fr"]
)
def test_the_band_has_the_logo_the_current_language_as_marked_text_and_a_link_to_the_other(
    built, code, other
):
    text = (built / code / "index.html").read_text(encoding="utf-8")
    band = band_of(text)

    assert (
        f'<a href="../{code}/"><img src="../logo.svg" alt="Europe Hybrid Incidents Tracker"></a>'
        in band
    )
    assert (built / "logo.svg").read_bytes() == (STATIC_DIR / "logo.svg").read_bytes()
    assert f'<span class="current" aria-current="true">{code.upper()}</span>' in band
    assert f">{code.upper()}</a>" not in band
    assert (
        f'<a href="../{other}/" hreflang="{other}" lang="{other}">'
        f"{other.upper()}</a>" in band
    )
    assert text.index("</header>") < text.index("<h1 ")


def test_the_four_tiles_have_a_label_a_value_and_the_line_of_the_overview(built):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    tiles = re.findall(
        r"<li>(.*?)</li>", text[text.index('<ul class="figures">') :], re.DOTALL
    )[:4]
    by_label = {
        re.search(r'class="label">([^<]*)<', tile).group(1): tile for tile in tiles
    }

    assert list(by_label) == [
        "Incidents",
        "Last 30 days",
        "Countries affected",
        "Officially attributed",
    ]
    assert (
        f'<a href="{DASHBOARD_URL}/events?lang=en">All incidents</a>'
        in by_label["Incidents"]
    )
    assert (
        f'<a href="{DASHBOARD_URL}/countries?lang=en">Rank countries</a>'
        in by_label["Countries affected"]
    )
    last_30 = by_label["Last 30 days"]
    assert '<span class="chip">0</span> ' in last_30
    assert last_30.endswith(
        '<span class="caption">vs. prior 30 days,</span> <span class="caption">EODI only</span></span>'
    )
    assert "<a " not in by_label["Last 30 days"]
    assert "By an authority" in by_label["Officially attributed"]
    assert "<a " not in by_label["Officially attributed"]


def test_the_footer_has_the_seven_links_and_the_licence_line_and_no_line_on_the_logs(
    built,
):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    footer = text[text.index("<footer>") : text.index("</footer>")]

    assert re.findall(r'<a href="([^"]*)">([^<]*)</a>', footer) == [
        (f"{DASHBOARD_URL}/data?lang=en", "Data and method"),
        (f"{DASHBOARD_URL}/credits?lang=en", "Credits"),
        (f"{DASHBOARD_URL}/about?lang=en", "About"),
        ("../en/privacy/", "Data and privacy"),
        (ERROR_FORM_URL, "Report an error"),
        (REPOSITORY_URL, "Source code"),
        (DOCUMENTATION_URL, "Documentation"),
    ]
    assert "<p>Code: Apache 2.0. Data: CC BY 4.0 and CC BY-NC 4.0.</p>" in footer
    assert "logs" not in footer


@pytest.mark.parametrize(
    ("last", "previous", "chip"),
    [(5, 2, "+3"), (2, 5, "-3"), (3, 3, "0"), (1500, 100, "+1,400")],
    ids=["up", "down", "same", "thousands"],
)
def test_the_change_of_the_last_30_days_has_a_plus_when_it_is_positive_and_the_minus_when_it_is_negative(
    last, previous, chip
):
    shown = SimpleNamespace(
        last_30=last, previous_30=previous, no_delay_sources=[], delayed_names=[]
    )

    line = site.tile_lines(shown)["Last 30 days"]

    assert f'<span class="chip">{chip}</span>' in line


@pytest.mark.parametrize(
    ("counted", "left_out", "tail"),
    [
        pytest.param(
            ["eodi"],
            ["Leiden"],
            ',</span> <span class="caption">EODI only</span>',
            id="a-source-note-after-a-comma",
        ),
        pytest.param([], [], "</span>", id="no-note-no-separator"),
        pytest.param(
            [],
            ["EODI"],
            '.</span> <span class="caption">No selected source is counted: each one publishes with a delay or has stopped.</span>',
            id="a-whole-sentence-after-a-full-stop",
        ),
    ],
)
def test_the_last_30_days_joins_the_source_note_with_a_comma_and_the_sentence_with_a_full_stop(
    counted, left_out, tail
):
    shown = SimpleNamespace(
        last_30=5, previous_30=2, no_delay_sources=counted, delayed_names=left_out
    )

    line = site.tile_lines(shown)["Last 30 days"]

    assert line.endswith(f'<span class="caption">vs. prior 30 days{tail}')


def figures_of(text, div_id):
    """The figures of a chart of a built page, by theme, and its config."""
    match = re.search(
        rf'<script type="application/json" id="{div_id}-figures">(.*?)</script>',
        text,
        re.DOTALL,
    )
    assert match
    return json.loads(match.group(1))


def test_each_chart_holds_its_light_and_dark_figure_with_the_colours_and_the_basemap_of_the_theme(
    built,
):
    for code in ("en", "fr"):
        text = (built / code / "index.html").read_text(encoding="utf-8")
        timeline = figures_of(text, "timeline")
        points = figures_of(text, "points-map")
        for name in ("light", "dark"):
            dark = name == "dark"
            colours = config_colours(dark)
            palette = charts.DARK_PALETTE if dark else charts.LIGHT_PALETTE
            template = timeline[name]["layout"]["template"]["layout"]
            assert template["plot_bgcolor"] == colours["backgroundColor"]
            assert template["paper_bgcolor"] == colours["backgroundColor"]
            traces = [t for t in points[name]["data"] if t["showlegend"]]
            used = {trace["marker"]["color"] for trace in traces}
            assert used
            assert used <= set(palette.values())
            assert {trace["cluster"]["opacity"] for trace in traces} == {
                charts.DARK_CLUSTER_OPACITY if dark else charts.LIGHT_CLUSTER_OPACITY
            }
            style = f"{SITE_URL}static/basemap-{name}-{code}-"
            assert style in json.dumps(points[name]["layout"]).replace("\\/", "/")
        assert timeline["light"] != timeline["dark"]
        assert points["light"] != points["dark"]
        assert [path for path in (built / "static").glob(f"basemap-dark-{code}-*.json")]


def test_the_page_draws_the_light_figure_unless_the_theme_script_says_dark(built):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")

    assert '<script src="../theme.js"></script>' in text
    assert text.count('if (window.pageTheme !== "dark")') == 2
    assert text.count("Plotly.newPlot(") == 2
    assert (built / "theme.js").read_text(encoding="utf-8") == site.THEME_SCRIPT


def test_the_page_wakes_the_dashboard_with_one_request_that_it_does_not_wait_for(built):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    head = text[: text.index("</head>")]
    (script,) = re.findall(r"<script>(fetch\(.*?)</script>", head)

    assert script == (
        f'fetch("{DASHBOARD_URL}/_stcore/health", '
        '{mode: "no-cors", cache: "no-store"}).catch(function () {});'
    )
    assert "robots.txt" not in text
    assert "await" not in script
    assert ".then(" not in script
    assert "fetch(" not in (built / "theme.js").read_text(encoding="utf-8")


def test_the_page_tells_the_wait_and_names_what_only_the_dashboard_gives_before_the_figures(
    built,
):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    button = text.index(f'<a class="button" href="{DASHBOARD_URL}/?lang=en">')
    wait = text.index("<p>The dashboard can take about one minute to open.</p>")
    note = text.index("<p>This page is a summary. Only the dashboard has the filters")
    figures = text.index('<ul class="figures"')

    assert button < wait < note < figures
    assert "the CSV downloads.</p>" in text


def band_of(text):
    """The band of a built page."""
    return text[text.index('<header class="band">') : text.index("</header>")]


@pytest.mark.parametrize("code", ["en", "fr"])
def test_each_language_has_a_privacy_page_with_its_links_its_contact_and_loads_only_the_theme_script(
    built, code
):
    other = "fr" if code == "en" else "en"
    text = (built / code / "privacy" / "index.html").read_text(encoding="utf-8")

    assert f'<li><a href="../../{code}/privacy/">' in text
    assert f'<a href="../../{other}/privacy/" hreflang="{other}"' in text
    assert f'<link rel="stylesheet" href="../../{site.STYLE_FILE}">' in text
    assert f'<a href="../../{code}/"><img src="../../{site.LOGO_FILE}"' in text
    assert f'<meta property="og:url" content="{SITE_URL}{code}/privacy/">' in text
    assert f'<a href="mailto:{PRIVACY_CONTACT}">{PRIVACY_CONTACT}</a>' in text
    assert re.findall(r'<script[^>]* src="([^"]*)"', text) == ["../../theme.js"]
    assert "fetch(" not in text


PAGES = [
    ("en", ""),
    ("fr", ""),
    ("en", "privacy/"),
    ("fr", "privacy/"),
]


@pytest.mark.parametrize("folder", ["", "en/privacy/"])
def test_each_page_gives_the_size_of_its_preview_image_and_says_what_it_shows(
    built, folder
):
    text = (built / folder / "index.html").read_text(encoding="utf-8")

    assert '<meta property="og:image:width" content="1200">' in text
    assert '<meta property="og:image:height" content="630">' in text
    assert '<meta property="og:image:alt" content="Map of Europe ' in text


def test_the_french_page_says_in_french_what_its_preview_image_shows(
    real_french_catalogue, built
):
    text = (built / "fr" / "index.html").read_text(encoding="utf-8")

    assert '<meta property="og:image:alt" content="Carte de l’Europe ' in text


def control_of(text):
    """The label, the values and the texts of the options, and the id of the control in the band of a built page."""
    band = band_of(text)
    label = re.search(r'<label for="([^"]*)">([^<]*)</label>', band)
    assert label
    select = re.search(rf'<select id="{label.group(1)}"[^>]*>(.*?)</select>', band)
    assert select
    return label.group(2), re.findall(
        r'<option value="([^"]*)">([^<]*)</option>', select.group(1)
    )


@pytest.mark.parametrize(("code", "folder"), PAGES)
def test_each_page_has_the_control_of_the_theme_in_the_band_next_to_the_language_switch(
    built, code, folder
):
    text = (built / code / folder / "index.html").read_text(encoding="utf-8")
    band = band_of(text)
    label, options = control_of(text)

    assert label == "Theme"
    assert options == [("system", "System"), ("light", "Light"), ("dark", "Dark")]
    assert band.index('class="theme-control"') < band.index('<nav class="languages">')
    assert f'<select id="{THEME_CONTROL_ID}" autocomplete="off">' in band
    assert f"document.getElementById({json.dumps(THEME_CONTROL_ID)})" in (
        built / "theme.js"
    ).read_text(encoding="utf-8")


@pytest.mark.parametrize("folder", ["", "privacy/"])
def test_the_french_page_shows_the_french_texts_of_the_control(
    real_french_catalogue, built, folder
):
    english = control_of((built / "en" / folder / "index.html").read_text("utf-8"))
    french = control_of((built / "fr" / folder / "index.html").read_text("utf-8"))

    assert [value for value, _ in french[1]] == [value for value, _ in english[1]]
    assert french[0] != english[0]
    assert not {text for _, text in french[1]} & {text for _, text in english[1]}


def lead_and_preview_of(built, code):
    """The page text, and the escaped project sentence and warning in the page language."""
    text = (built / code / "index.html").read_text(encoding="utf-8")
    with i18n.language_of(code):
        return text, html.escape(str(PROJECT_SENTENCE)), html.escape(str(WARNING))


def test_the_english_lead_is_the_project_sentence_and_the_warning_and_the_preview_holds_the_sentence(
    built,
):
    text, sentence, warning = lead_and_preview_of(built, "en")
    head = text[: text.index("</head>")]

    assert (
        f'<h1 class="front-title">Europe Hybrid Incidents Tracker</h1>\n<p>{sentence} {warning}</p>'
        in text
    )
    assert f'<meta name="description" content="{sentence}">' in head
    assert f'<meta property="og:description" content="{sentence}">' in head
    assert "hybrid activity" not in text


def test_the_french_lead_is_the_french_project_sentence_and_the_warning_and_the_preview_holds_the_sentence(
    real_french_catalogue, built
):
    text, sentence, warning = lead_and_preview_of(built, "fr")
    head = text[: text.index("</head>")]
    with i18n.language_of("en"):
        english = html.escape(str(PROJECT_SENTENCE))

    assert sentence != english
    assert (
        f'<h1 class="front-title">Europe Hybrid Incidents Tracker</h1>\n<p>{sentence} {warning}</p>'
        in text
    )
    assert f'<meta name="description" content="{sentence}">' in head
    assert f'<meta property="og:description" content="{sentence}">' in head
    assert "hybrid activity" not in text
    assert "activité hybride" not in text


@pytest.mark.parametrize(("code", "folder"), PAGES, ids=lambda value: value or "front")
def test_each_link_to_the_dashboard_holds_the_language_of_the_page_and_the_wake_request_none(
    built, code, folder
):
    text = (built / code / folder / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'href="(https://hybrid-tracker\.onrender\.com[^"]*)"', text)

    assert len(links) == (3 if folder else 8)
    assert all(f"?lang={code}" in link for link in links)
    assert "lang" not in site.wake_script()


def test_the_project_sentence_of_the_readme_and_the_package_is_the_shared_text():
    sentence = str(PROJECT_SENTENCE)
    readme = " ".join(
        (ROOT / "README.md").read_text(encoding="utf-8").split("\n\n")[1].split()
    )
    description = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["description"]

    assert readme == sentence
    assert description == sentence


def where_section_of(built):
    """The Where section of the built English front page: its heading, then up to its end."""
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    start = text.index("<h2>Where</h2>")
    return text[start : text.index("</section>", start)]


def test_the_english_map_help_holds_its_two_blocks_and_names_no_list_and_no_filter(
    built,
):
    under_map = where_section_of(built)

    assert "<details><summary>Markers and legend</summary>" in under_map
    assert (
        "<details><summary>Sources with and without coordinates</summary>" in under_map
    )
    assert "list under the map" not in under_map
    assert "Domain filter" not in under_map


def test_the_french_map_help_holds_its_two_blocks_and_not_the_french_text_of_the_list_and_the_filter(
    real_french_catalogue, built
):
    text = (built / "fr" / "index.html").read_text(encoding="utf-8")
    under_map = text[text.index('id="points-map"') :]
    with i18n.language_of("fr"):
        french = map_notes(["EODI"], [])
    with i18n.language_of("en"):
        english = map_notes(["EODI"], [])
    (markers, _), (sources, _) = french.blocks

    assert f"<details><summary>{html.escape(markers)}</summary>" in under_map
    assert f"<details><summary>{html.escape(sources)}</summary>" in under_map
    list_text, _, filter_text = french.blocks[0][1]
    assert list_text != english.blocks[0][1][0]
    assert filter_text != english.blocks[0][1][2]
    assert html.escape(list_text) not in under_map
    assert html.escape(filter_text) not in under_map


def test_the_count_line_stands_under_the_where_heading_outside_the_blocks(built):
    section = where_section_of(built)
    text = (built / "en" / "index.html").read_text(encoding="utf-8")

    assert section.startswith(
        "<h2>Where</h2>\n<p>8 of 18 incidents have a point on the map, all from EODI.</p>\n"
    )
    assert section.index("have a point") < section.index("<details>")
    assert '<span class="label">Incidents</span> <span class="value">18</span>' in text


def test_the_count_line_names_each_source_with_coordinates(sample_data_dir, tmp_path):
    events = read_all_events()
    events.loc[events["source"] == "leiden", ["lat", "lon"]] = [52.16, 4.49]

    section = where_section_of(build_from(events, tmp_path))

    assert section.startswith(
        "<h2>Where</h2>\n<p>16 of 18 incidents have a point on the map, all from EODI, Leiden.</p>"
    )


NEWEST = "eodi:EODI-2026-00148"
"""The newest incident of the sample events, first of the lines of the default filters."""

LATEST_TITLES = [
    "Possible drone flies over Moldovan airspace after massive attacks on Ukraine",
    "Drones over Hanover airport force flight diversions",
    "A Gerbera drone crashes onto a house in Cuhureștii de Jos, Moldova",
    "Possible drones fly over Beauvechain military base and other locations in Belgium",
    "Vilnius airport closure due to suspected balloons",
]
"""The titles of the first five lines of the default filters, in their order."""

LATEST_SECTION = re.compile(
    r'<section class="latest-block"><h2>([^<]*)</h2>\n<ol class="latest">\n(.*?)\n</ol>\n'
    r'<p class="caption">([^<]*)</p></section>',
    re.DOTALL,
)


def latest_of(text):
    """The heading, the items and the caption of the section of the newest incidents.

    Each item is its text with no tag, and the addresses that it links.
    """
    heading, items, caption = LATEST_SECTION.search(text).groups()
    return (
        html.unescape(heading),
        [
            (
                " ".join(
                    html.unescape(
                        re.sub(r"<[^>]+>", "", item.replace("<br>", " "))
                    ).split()
                ),
                re.findall(r'href="([^"]*)"', item),
            )
            for item in items.split("<li>")[1:]
        ],
        html.unescape(caption),
    )


def clustered(events):
    """These events with one incident for each row, as the tables of the dataset have them."""
    return events.assign(
        cluster_id=events["event_id"], n_sources=1, is_canonical=True
    ).reset_index(drop=True)


def latest_in(events, tmp_path):
    """Build the site from these events and read the section of the newest incidents of the English page."""
    text = (build_from(events, tmp_path) / "en" / "index.html").read_text("utf-8")
    return latest_of(text)


@pytest.mark.parametrize("code", ["en", "fr"])
def test_the_five_newest_incidents_come_after_the_refresh_line_and_before_the_timeline_with_the_heading_and_caption_of_the_overview(
    built, code
):
    text = (built / code / "index.html").read_text(encoding="utf-8")

    heading, items, caption = latest_of(text)

    with i18n.language_of(code):
        assert heading == latest_heading()
        assert caption == latest_caption(5, rough_dates=False)
    assert text.index(
        "Data from 2 sources: EODI (drones), Leiden (Russian operations)."
    ) < text.index('<ol class="latest">')
    assert text.index("</ol>") < text.index('id="timeline"')
    starts = [
        f"{date} {title}"
        for date, title in zip(
            ["2026-09-26", "2025-12-26", "2025-11-25", "2025-11-17", "2025-10-04"],
            LATEST_TITLES,
        )
    ]
    assert len(items) == 5
    assert [item[0][: len(start)] for item, start in zip(items, starts)] == starts


def test_each_item_gives_the_countries_the_domain_the_status_and_the_linked_source_of_its_incident(
    built,
):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")

    _, items, _ = latest_of(text)

    assert items[0] == (
        (
            "2026-09-26 Possible drone flies over Moldovan airspace after massive attacks "
            "on Ukraine Moldova · Air · Status Reported, not confirmed · Source EODI"
        ),
        ["https://droneobservatory.eu/EODI-2026-00148"],
    )
    assert items[1][0].endswith("Germany · Air · Status Confirmed · Source EODI")
    assert items[1][1] == ["https://droneobservatory.eu/EODI-2025-00001"]


def test_the_french_page_lists_the_newest_incidents_with_the_french_heading_caption_and_labels_and_the_title_of_the_source(
    real_french_catalogue, built
):
    text = (built / "fr" / "index.html").read_text(encoding="utf-8")
    with i18n.language_of("fr"):
        caption = html.escape(latest_caption(5, rough_dates=False))
    with i18n.language_of("en"):
        english = html.escape(latest_caption(5, rough_dates=False))

    heading, items, _ = latest_of(text)

    assert caption != english
    assert f'<p class="caption">{caption}</p></section>' in text
    assert heading == "Derniers incidents"
    assert items[0][0] == (
        "2026-09-26 Possible drone flies over Moldovan airspace after massive attacks "
        "on Ukraine Moldavie · Aérien · Statut Signalé, non confirmé · Source EODI"
    )


def test_an_approximate_date_and_a_month_date_show_as_the_tables_of_the_dashboard_write_them(
    sample_data_dir, tmp_path
):
    events = read_all_events()
    newest = events["event_id"] == NEWEST
    events.loc[newest, "date_precision"] = "approximate"
    second = events["event_id"] == "eodi:EODI-2025-00001"
    events.loc[second, "date_precision"] = "month"

    _, items, _ = latest_in(events, tmp_path)

    assert items[0][0].startswith("2026-09-26~ Possible drone")
    assert items[1][0].startswith("2025-12 Drones over Hanover")


@pytest.mark.parametrize(
    ("precision", "whole"),
    [("approximate", False), ("month", True), ("year", True)],
    ids=["approximate-day", "month", "year"],
)
def test_the_caption_of_the_latest_incidents_explains_the_dates_known_to_the_month_or_the_year_and_not_an_approximate_day(
    sample_data_dir, tmp_path, precision, whole
):
    events = read_all_events()
    events.loc[events["event_id"] == NEWEST, "date_precision"] = precision

    _, _, caption = latest_in(events, tmp_path)

    assert caption.startswith("The 5 incidents with the newest dates")
    assert caption.endswith("1 January in the order.") is whole


def test_an_incident_from_two_sources_names_each_source_once_in_the_source_order_with_its_first_link_and_the_number_of_several_records(
    sample_data_dir, tmp_path
):
    events = clustered(read_all_events())
    leiden = events["source"] == "leiden"
    later, earlier = events.index[leiden][:2]
    events.loc[[later, earlier], "cluster_id"] = NEWEST
    events.loc[later, ["date", "url"]] = ["2026-09-20", "https://example.org/later"]
    events.loc[earlier, ["date", "url"]] = ["2026-09-18", "https://example.org/earlier"]
    events.loc[[later, earlier], "n_sources"] = 2
    events.loc[events["event_id"] == NEWEST, "n_sources"] = 2

    _, items, _ = latest_in(events.iloc[::-1], tmp_path)

    assert items[0][0].endswith("Source EODI, Leiden (2 records)")
    assert items[0][1] == [
        "https://droneobservatory.eu/EODI-2026-00148",
        "https://example.org/earlier",
    ]
    assert all("Leiden" not in item[0] for item in items[1:])
    assert all(len(item[1]) == 1 for item in items[1:])


def test_an_incident_with_no_country_has_no_country_text_and_no_empty_mark(
    sample_data_dir, tmp_path
):
    events = read_all_events()
    events.loc[events["event_id"] == NEWEST, "countries"] = ""

    _, items, _ = latest_in(events, tmp_path)

    assert items[0][0] == (
        "2026-09-26 Possible drone flies over Moldovan airspace after massive attacks "
        "on Ukraine Air · Status Reported, not confirmed · Source EODI"
    )


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", None], ids=["scheme", "missing"]
)
def test_a_source_url_that_is_not_a_web_address_gives_the_name_as_text_and_a_title_with_a_tag_shows_as_text(
    sample_data_dir, tmp_path, url
):
    events = read_all_events()
    newest = events["event_id"] == NEWEST
    events.loc[newest, "url"] = url
    events.loc[newest, "title"] = "<script>alert(2)</script>"

    out = build_from(events, tmp_path)
    text = (out / "en" / "index.html").read_text(encoding="utf-8")
    _, items, _ = latest_of(text)

    assert items[0] == (
        "2026-09-26 <script>alert(2)</script> Moldova · Air · Status Reported, not confirmed · Source EODI",
        [],
    )
    assert "<script>alert(2)" not in text
    assert "javascript:" not in text


@pytest.mark.parametrize(
    ("rows", "caption"),
    [
        (1, "The incident with the newest date."),
        (3, "The 3 incidents with the newest dates, newest first"),
    ],
    ids=["one", "three"],
)
def test_a_page_with_fewer_than_five_incidents_lists_each_and_the_caption_has_the_form_for_that_count(
    sample_data_dir, tmp_path, rows, caption
):
    events = read_all_events()
    events = events[events["source"] == "eodi"].sort_values("date").head(rows)

    _, items, text = latest_in(events, tmp_path)

    assert len(items) == rows
    assert text.startswith(caption)


def chart_element_of(text, div_id):
    """The attributes of the element of a chart in a built page, as a dictionary."""
    match = re.search(rf'<div id="{div_id}"([^>]*)>', text)
    assert match
    return dict(re.findall(r'([\w-]+)="([^"]*)"', match.group(1)))


@pytest.mark.parametrize("code", ["en", "fr"])
def test_each_chart_has_the_role_figure_and_the_name_that_says_what_it_shows_in_the_page_language(
    built, code
):
    text = (built / code / "index.html").read_text(encoding="utf-8")

    with i18n.language_of(code):
        timeline = {timeline_alt(True), timeline_alt(False)}
        points = points_map_alt()
    named = [chart_element_of(text, "timeline"), chart_element_of(text, "points-map")]
    assert [chart["role"] for chart in named] == ["figure", "figure"]
    assert html.unescape(named[0]["aria-label"]) in timeline
    assert html.unescape(named[1]["aria-label"]) == points
    assert named[0]["aria-label"] != named[1]["aria-label"]


def timeline_table_of(text):
    """The timeline table of a built page: its head, then each row as its header and the text of its cells."""
    start = text.index("<table")
    table = text[start : text.index("</table>", start)]
    head = re.findall(r'<th scope="col">(.*?)</th>', table)
    rows = {
        row[0]: row[1]
        .replace("</td><td>", "|")
        .removeprefix("<td>")
        .removesuffix("</td>")
        .split("|")
        for row in re.findall(r'<tr><th scope="row">(.*?)</th>(.*?)</tr>', table)
    }
    return head, rows


@pytest.mark.parametrize("code", ["en", "fr"])
def test_the_table_of_the_timeline_gives_the_counts_of_the_bars_and_an_empty_cell_where_no_bar_is_drawn(
    built, code
):
    text = (built / code / "index.html").read_text(encoding="utf-8")
    bars = {}
    for trace in figures_of(text, "timeline")["light"]["data"]:
        for day, count in zip(trace["x"], decoded(trace["y"]), strict=True):
            bars[(day[:7], trace["name"])] = int(count)

    head, rows = timeline_table_of(text)

    domains = head[1:]
    shown = {
        (period, domain): int(cell.replace(chr(0x202F), ""))
        for period, cells in rows.items()
        for domain, cell in zip(domains, cells, strict=True)
        if cell
    }
    assert shown == bars
    assert shown
    assert all(len(cells) == len(domains) for cells in rows.values())
    assert any(cell == "" for cells in rows.values() for cell in cells)


def test_the_table_of_the_timeline_comes_under_its_chart_in_a_closed_details_with_its_note_and_name(
    built,
):
    text = (built / "en" / "index.html").read_text(encoding="utf-8")
    section = text[text.index('id="timeline"') : text.index("<h2>Where</h2>")]

    assert section.index("</script>") < section.index("<details><summary>Incidents per")
    assert "<details open" not in section
    assert "<summary>Incidents per month, as a table</summary>" in section
    assert '<table aria-label="Incidents per month, by domain">' in section
    assert (
        "An empty cell means no incident. A month with no incident has no row."
        in section
    )


@pytest.mark.parametrize("code", ["en", "fr"])
def test_the_points_map_has_a_link_to_the_incidents_on_the_map_in_the_language_of_the_page(
    built, code
):
    text = (built / code / "index.html").read_text(encoding="utf-8")
    under_map = text[text.index('id="points-map"') :]

    with i18n.language_of(code):
        label = i18n.gettext("List the incidents on the map")
    assert (
        f'<a href="{DASHBOARD_URL}/{INCIDENTS_PATH}?lang={code}&amp;where=located">{label}</a>'
        in under_map
    )


@pytest.mark.parametrize(
    ("code", "cells"),
    [
        ("en", ["1,234", ""]),
        ("fr", ["1\u202f234", ""]),
    ],
)
def test_a_table_gives_row_and_column_headers_the_numbers_of_the_page_language_and_empty_cells(
    code, cells
):
    table = pd.DataFrame(
        {
            "Month": ["2026-01"],
            "Air <b>": pd.array([1234], dtype="Int64"),
            "Sea": pd.array([pd.NA], dtype="Int64"),
        }
    )

    with i18n.language_of(code):
        text = table_html(table, "Label", "Name", "Note", "Hint")

    assert '<th scope="col">Air &lt;b&gt;</th>' in text
    assert '<tr><th scope="row">2026-01</th>' in text
    assert "".join(f"<td>{cell}</td>" for cell in cells) in text
    assert "NA" not in text.replace("Name", "")
    assert '<table aria-label="Name">' in text
    assert 'role="region" tabindex="0" aria-label="Label"' in text
    assert '<p class="caption scroll-hint">Hint</p>' in text


def test_a_table_with_no_row_gives_no_element():
    assert (
        table_html(pd.DataFrame({"Month": pd.Series(dtype=str)}), "L", "N", "T", "H")
        == ""
    )


@pytest.mark.parametrize("code", ["en", "fr"])
def test_each_title_of_the_newest_incidents_is_in_an_element_marked_english(
    built, code
):
    text = (built / code / "index.html").read_text(encoding="utf-8")
    items = LATEST_SECTION.search(text).group(2)

    titles = re.findall(r'<span class="title" lang="en">([^<]*)</span>', items)

    assert [html.unescape(title) for title in titles] == LATEST_TITLES
    assert items.count('class="title"') == len(LATEST_TITLES)
