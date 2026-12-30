# Change the app

Add a page, a filter or a text to the dashboard, choose the data that it reads, refresh
the files of its maps, and record it again after a change of look. The dashboard is a
Streamlit app.

## Find the code

The [codemap](architecture.md#codemap) gives the role of every folder. These files of
the app matter most:

- `src/streamlit_app.py`: the frame of every page. On each run it reads the data, draws
  the menu and the filters, runs the chosen page, then draws the footer.
- `src/start.py`: the entry of the image. It serves the same app and fills its caches in
  the background, so that the first visitor waits less.
- `src/app/page_<name>.py`: one module for each page. `navigation.py` lists the pages.
- `src/app/sidebar.py` and `src/app/filter_query.py`: the filters, and their form in the
  address of the page.
- `src/app/blocks.py`: the elements that more than one page draws, such as the row of
  tiles.
- `src/app/cache.py`: every cached function, so that all the pages share the same tables
  and charts.

A page only connects widgets to functions. The functions that make its texts, tables and
charts are in `src/tracker/display/`, which does not know Streamlit: see
[Display package](architecture.md#display-package). The layer rule stops at the app: see
[Layers](architecture.md#layers).

## Follow the app rules

Tests check each of these rules:

| Rule | Reason | Test |
| --- | --- | --- |
| Import Streamlit in `src/app/`, `src/streamlit_app.py` and `src/start.py` only. | The front page is built where Streamlit is not installed, and another front end can replace the app. | `tests/test_layers.py` |
| Give each link and each button a Material icon. | They then stand apart from the text around them. The app serves the font of these icons itself. | `tests/test_layers.py` |
| On the pages of text, pass `width=TEXT_WIDTH` to each `st.markdown` and `st.caption`. | A line stays near 80 characters, the limit of WCAG 2.2, 1.4.8. | `tests/test_layers.py`, for the pages in its list `TEXT_PAGES` |
| Give each chart and each table a name with `alt`. | A screen reader says the name. | `tests/test_accessible_names.py` |
| Send CSS only as [record 0005](decisions/0005-pages-and-design.md#custom-css) allows. | A colour set in CSS fits one theme only, and a selector on the inside of Streamlit can break at an upgrade. | `tests/test_css.py` |
| Draw the points map with `draw_points_map` of `src/app/points_map.py`. Call no component elsewhere. | It is the one component that [record 0005](decisions/0005-pages-and-design.md#custom-css) accepts, and one call to change when Streamlit keeps the map by itself. | `tests/test_css.py` |
| End a page with `return`, never with `st.stop`. | The footer is drawn after the page. | `tests/test_app.py` |

## Add a page

1. Write `src/app/page_<name>.py`, with the constants `URL_PATH`, `TITLE` and
   `DESCRIPTION` and a function `render`. The shortest model is `page_privacy.py`.
   [Add its texts](#change-a-text) to the translation.
2. Add one `st.Page` to `pages` in `navigation.py`. Its docstring gives the rules of the
   address and the way to link another page.
3. For a page outside the menu, set `visibility="hidden"` and add a link to it in
   `footer.py`.
4. If the page reads no filter, add it to `NO_FILTER_PAGES` in `navigation.py`. The
   sidebar then shows the filters as disabled.
5. Add the module to `DASHBOARD_MODULES` in `src/start.py`, so that the image loads it
   before the first visit.
6. Add its address to `PAGE_PATHS` in `tests/test_app.py`. For a page of text, add its
   file to `TEXT_PAGES` in `tests/test_layers.py`.
7. In `tests/test_app.py`, add the page to what the menu test and the document title test
   expect. For a page in the footer, add it to `FOOTER_LINKS`.

The tests that open every page read `PAGE_PATHS`. The
[browser tests](checks.md#run-the-browser-tests) read the list of the pages from the app.

Choose the address with care, because a later change breaks the links that readers saved
([Cool URIs don't change](https://www.w3.org/Provider/Style/URI)). For this reason, the
addresses `map`, `countries` and `data` do not follow the labels of the menu. The Overview
is the default page: Streamlit serves it at the root, and `/overview` finds no page.

## Add a filter

The address of the page, the button "Reset filters" and the links between pages follow
from these steps:

1. In `src/tracker/display/views.py`, add the field to `Filters` and to `Filters.of`, and
   its default to `default_selection`. The front page and the warm-up of the caches read
   this default too.
2. In the same file, add the column that the filter reads to `FILTER_COLUMNS`, apply the
   filter to the rows in `passing_rows`, and pass it in `build_tables`. Test the rule in
   `tests/test_views.py`.
3. Add its key to `src/app/filter_query.py`, with the name of the field. The key is also
   the name of the filter in the address.
4. In `render` of `src/app/sidebar.py`, add a call of `start_from_link`, the widget, and
   the value of the filter in `Filters.of` and in `values`. Draw the widget with
   `option_labels`, which keeps the choice when the language changes, and pass
   `disabled=not uses_filters`, for the pages that read no filter.
5. Add its key to `FILTER_KEYS` in `tests/test_app.py`, and a value other than its default
   to `FAR_FROM_DEFAULT` in `tests/test_app_reset.py`. The tests of the disabled filters
   and of "Reset filters" then cover it.
6. [Add its texts](#change-a-text) to the translation.

A new filter does not move the points map: only "Countries" does.

These steps are for a filter that takes a list of values. A filter with one value, such as
Period, has its default in `default_filters` of `views.py` and in `filter_defaults` of
`filter_query.py`.

## Change a text

The app is in English and French, and the English text is in the code. Wrap a text with
`gettext`, `ngettext` or `lazy_gettext` of `tracker.display.i18n`. In the registry of the
sources, mark it with `translatable` of `tracker.sources.base`. Then extract the texts and
commit the changed `messages.pot`:

```bash
uv run pybabel extract -F babel.cfg -k lazy_gettext -k translatable --project=hybrid-tracker -o src/tracker/locales/messages.pot src
```

Then update the French catalogue from the template:

```bash
uv run pybabel update -i src/tracker/locales/messages.pot -d src/tracker/locales -l fr
```

It adds each new text with an empty French text, and marks as fuzzy each French text whose
English changed. Write or correct the French, then remove the mark.

The French goes in the catalogue, `src/tracker/locales/fr/LC_MESSAGES/messages.po`, in
the same pull request. It uses the words of the glossary,
`src/tracker/locales/fr/glossary.md`. Until the French is written, use these two
commands, which leave it out:

```bash
uv run python scripts/check_translations.py app --english-only
uv run pytest -m "not real_french"
```

To see the French on your machine, compile the catalogue first:
`uv run pybabel compile -d src/tracker/locales`. The compiled files are not in the
repository.

CI runs `check_translations.py app` with no option. It fails when the template does not
follow the code, when a French text is missing or out of date, and when a French text
breaks a rule of placeholders or typography. The docstring of the script gives each rule.

The French pages of the dashboard also show English texts: the quotes of sources, and the
fields of an incident that stay as the source writes them (for example the title and the
subcategory). These texts have no mark of their language, which WCAG 2.2, criterion 3.1.2
(Language of Parts, level AA), asks for: a screen reader can read them with French
pronunciation. This is a known gap. Streamlit 1.68.0, the pinned version, has no
parameter for the language of a text, and the app sends no HTML for its texts
(`tests/test_css.py` refuses `unsafe_allow_html`). `st.html` is not used for it, because
record 0005 ("Custom CSS") keeps each use of it as a reviewed exception. The titles on
the front page of the site are marked, because the site builds its own HTML.

## Dashboard data

The app always reads the NonCommercial dataset, `sam-bot/europe-hybrid-incidents-nc`, which
holds the rows of every source. It reads these files at one revision:

- `events.parquet`: the events;
- `quality.parquet`: the dates of each source;
- `threat_actors.parquet`: the aliases and the countries of the groups;
- `gnss_layer.parquet`: the GNSS interference layer;
- the oldest and the newest month file of each context source: its first and its newest
  day.

When a file other than `events.parquet` cannot be read, the app logs a warning and shows
the events without it. When the Hub does not answer, or the revision does not exist, the
app shows [an earlier read or the snapshot](high-level-design.md#app-front-page-and-docs),
and the footer says so. The snapshot holds the events only, from the head of `main` of the
dataset when the image was built. A data run builds no image, so the snapshot can be
several publishes old.

Two environment variables change what the app reads. Set the first one on the Render
service to [roll back](operations.md#show-earlier-data) the data:

| Variable | Default | Value |
| --- | --- | --- |
| `HYBRID_TRACKER_REVISION` | `main` | A branch, a tag or a commit of the NonCommercial dataset, for example `v2.13.0`. |
| `HYBRID_TRACKER_SNAPSHOT_DIR` | `data/snapshot` | The folder of the snapshot. |

## Refresh the map files

The two maps of the page Geography draw files of `src/static/`. Each file changes only
when you run the script that makes it:

- `scripts/cut_country_map.py`, the shapes of the countries: for a new version of Natural
  Earth. Change `VERSION` in the script first.
- `scripts/make_basemap_styles.py`, the styles of the points map: for a newer style of
  OpenFreeMap, or a new language of the app.
- `scripts/make_gnss_cells.py`, the cells of the GNSS interference layer: the shapes of
  both sizes (about 45 km and about 120 km) and the table that gives the larger cell of
  each small cell. Run it for a new version of `h3`, or a change of the area in
  `src/tracker/sources/stanford.py`. The three files come from one run, because an id is a
  position in a list of cells.
- `scripts/make_country_outline.py`, an empty file that Plotly asks for: for an
  upgrade of Streamlit that leaves the countries map empty. Change the script first,
  because a new run alone gives the same file.

For each of them:

1. Run the script, for example `uv run python scripts/cut_country_map.py`. Its docstring
   says what it writes and when it stops.
2. Run `uv run pytest`. The tests compare the files with the tables that name them.
3. [Start the app](index.md#run-locally) and look at both maps, in the light and the dark
   theme, also with the GNSS interference layer on, at a zoom under 3.5 (the larger cells) and
   from 3.5 (the small cells). When a file does not load, the map
   or the layer is empty and only the console of the browser gives the error.
4. Commit together all that the script wrote: the files (both shapes files of the GNSS
   cells), `src/static/NOTICE.txt` and the table in `src/tracker/reference/`.

The points map also loads a plotly.js file, which is not in the repository. It is a
copy of the script of the installed `plotly` package, `src/static/plotly-<hash>.min.js`,
and git ignores it. The image build writes it, and a local start writes it at the first call
of `ensure_plotly_js` in `tracker.display.plotly_file`. A new version of `plotly` needs no
action: the name changes with the content, the old file goes, and the CI check of the
container compares the served file with the package. To write it by hand, run
`uv run python -m tracker.display.plotly_file`.

## Record the dashboard again

Two files show the dashboard in use: `docs/img/dashboard.gif`, the picture of the README,
and `docs/_static/dashboard.mp4`, the video of the page
[Watch the dashboard](dashboard-video.md). `browser_tests/record_dashboard.py` makes both.
Run it when a change of the look or of the filters makes them wrong. It needs `ffmpeg`, and
the Chromium of the [browser tests](checks.md#run-the-browser-tests).

1. [Start the app](index.md#run-locally) from your checkout.
2. Run `uv run --group browser python browser_tests/record_dashboard.py`. For an app at
   another address than `http://127.0.0.1:8501`, give it with `--base-url`.
3. Play both files. If a map is still empty when the next step starts, the background map
   came late: run the script again.
4. Correct the texts that say what the files show: the alternative text of the picture in
   `README.md`, and the steps, the counts and the day in `docs/dashboard-video.md`.
5. Commit each file one time, when it is final: git keeps every version of it. If the
   commit hook refuses a video of more than 1 MB, raise `-crf` a little in
   `VIDEO_OPTIONS` of the script, and record again.

The picture plays one time and stops in less than five seconds, because a reader cannot
pause it:
[WCAG 2.2, 2.2.2](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html) asks
for a way to pause a picture that moves for longer. Show a longer use in the video, which
has controls.
