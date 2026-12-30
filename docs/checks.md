# Run the checks

Run these commands before a push. They are the commands of the checks that each
pull request must pass, from `.github/workflows/ci.yml`:

```bash
# Install once for the four checks below
uv sync --locked --group docs

# Lint
uv run ruff check . && uv run ruff format --check .
uv run --locked mypy

# Tests
uv run python scripts/check_translations.py app
uv run pybabel compile -d src/tracker/locales
uv run pytest -n auto --cov

# Docs
uv run sphinx-build -W --keep-going -b html docs docs/_build/html
npm ci --prefix scripts/mermaid
uv run python scripts/check_mermaid.py

# Changelog (needs the full history and the tags)
uv run python scripts/check_changelog.py
uv run pytest tests/test_changelog_draft.py::test_the_history_gives_the_eight_data_entries_once_each
```

The fifth check, `Docker build check`, builds the image, starts it and
[runs the browser tests](#run-the-browser-tests) against it. `Docs` waits for
`Lint`, and the other checks run at the same time.

- mypy is strict on `src/tracker` and standard on the app. On a
  `# type: ignore`, write the error code and a reason.
- The tests include the dashboard, run headless on sample data. They fail when
  the coverage of `src/tracker` and `src/app` is under `fail_under` in
  `pyproject.toml`. Without `--cov`, nothing checks the coverage. The page script
  `src/streamlit_app.py` is not counted, because the tests run it as a script.
- The tests run the Python examples of [Load the data](load-the-data.md) on sample
  data. After a change of that page, run `uv run python scripts/check_examples.py`: it
  runs every example on the published data. The daily data run does the same. A pull
  request does not, because it must not fail when Hugging Face is down.
- No check downloads from a source. A broken adapter shows on the next data run.

## Run the browser tests

The browser tests open each page of the app in Chromium, in both languages, both
themes and both widths. They also scan each page with axe for accessibility
faults, and look for a text that is cut or lies under the buttons of a chart or a
table. Run them against a local container of the image:

```bash
docker build -t hybrid-tracker:local .
docker run -d --name tracker-local -p 8501:8501 hybrid-tracker:local
curl -s -o /dev/null --retry 30 --retry-all-errors --retry-delay 2 http://127.0.0.1:8501/_stcore/health
uv sync --locked --group docs --group browser
uv run --group browser playwright install --only-shell chromium
uv run --group browser pytest browser_tests --base-url http://127.0.0.1:8501 --check-timeout 20 -n 2 --dist loadgroup
docker rm -f tracker-local
```

Do not start or stop another container while the tests run: a change of the
Docker network drops the requests of the browser. More than 2 workers do not make
the run shorter. The screenshots go to `browser-screenshots/`, or to the folder that
`--screenshots-dir` gives. `uv run pytest` with no path runs no browser test.

To test an app that you started from the checkout, first compile the French
catalogue with the `pybabel compile` command above: the `.mo` files are not
committed. Then give the address of the app to `--base-url`.

`browser_tests/test_front_page.py` needs no running app: it builds the front page
from sample events and serves it. `browser_tests/test_print_charts.py` also needs none:
it prints a small app with one chart. `browser_tests/test_gnss_map.py` needs none either: it
draws the points map with the GNSS layer on a plain land. The tests of
`browser_tests/test_points_map.py` start a small app with invented incidents, and check
that the map stays in the page when a filter changes, that it keeps the zoom, the place
and the hidden entries of the legend in another language and theme, that it goes to the
countries that the reader picks and for no other filter, that the old map
stays in view until the new one is drawn, that it fills the window and goes back to its
size, that a printed page has the map, and what a reader sees when a file of the map does
not come. Only its last two tests open the Geography page of the running app.

### Correct a contrast fault

Correct the text or its colour. Do not add a case to the scan: it leaves out two
kinds of text only, which `is_tolerated` in `browser_tests/checks.py` gives with
their reasons.

The scan does not judge the contrast of these texts, so check them in another way:

- the text of a chart;
- the cells of a table and the labels of the map, which are drawn in a canvas;
- the content of an iframe;
- what a click opens, except the detail of an incident with "All fields" open;
- the options that scroll inside a filter;
- the closed sidebar at phone width;
- the end of the sidebar when it is longer than the page (About).

### Correct a cut or covered text

The message names the page, and quotes the text or gives the contrast of the icon.

- `text cut in a tile or a link`: Streamlit hides what does not fit on one line. Use a
  shorter text with the same meaning in both languages, or a caption, which wraps.
  The text under `TILE_MIN_WIDTH` in `src/app/blocks.py` gives the room of a tile.
- `text under a button bar`: for a chart, call `set_layout` of `src/tracker/display/charts.py` on
  the figure. It keeps a strip for the buttons at the top and puts the legend under it.
  For a table, draw it with `data_table` of `src/app/blocks.py`, which keeps a space
  above it.
- `icon of a chart button`: the icon is under 3:1 on the colour of the page. Correct
  `BUTTON_COLOR` in `src/tracker/display/charts.py`.

The check reads a page as it opens. It does not see the content of a closed expander,
the cells of a table or the labels of a map.

### Add a browser test

Open a page of the app with the `open_page` fixture, which checks and scans it.
For another page, call the functions that it needs from `browser_tests/checks.py`
(`axe_faults`, `cut_text_faults`, `button_bar_faults`), so that each check has one
definition.

A test file that looks for a free port and then starts a server on it needs the
mark `xdist_group("checks")`, the same group as `browser_tests/test_checks.py`. With
no mark, or with another group, two workers can take the same port.

## Measure the memory

The free plan of the host gives 512 MB of memory and 0.1 CPU. The measure runs the
image in a container with these limits and without its `HEALTHCHECK`, which would
start a second Python process in the measured cgroup.
Build the image first, from the root of the repository, then run the script. It
does three runs and prints the highest sum. A run takes about 30 minutes, so the
command takes about an hour and a half:

```bash
uv run --group browser playwright install --only-shell chromium
docker build -t hybrid-tracker-memory:local .
uv run --group browser python scripts/measure_memory.py --image hybrid-tracker-memory:local
```

Each run starts a new container, loads the Geography page with the GNSS layer on
for 180 steps, and then holds five sessions open with the layer on. The 80 steps of
the plan (each period, both themes, both languages, five filter variants) fill the
64 entries of the map cache; the next 100 play the plan again, and each of them
misses the cache and pushes out another map, so the memory after a full cache
shows. A step is a change of the period or of the language in an open session, not
a new page load: the layer stays on, and the map is the same. The script prints the
memory after each session of the fill and with the five sessions open. It reads the
files on the host, not with `docker exec`, which would add its own pages to the
cgroup; this needs Docker with the systemd cgroup driver.

The result is `memory.peak` of the cgroup of the container, plus `RssFile` of the
app process, minus `file_mapped` of `memory.stat`. The unit is MB of
1024 x 1024 bytes, as the Docker limit, and the threshold is 410 of 512 MB. A
container that the kernel stops for lack of memory ends the run, and the message
gives its state. `--loads N` with N under 64 does not give the measure.

The script removes its container, named `measure-memory-<hex>`, at the end, also
after an error, and touches no other container, network or image. Only a `kill -9`
of the script leaves a container behind: then remove the `measure-memory-*`
container by hand.

## Fix a failed check

Read the log of the failed job first. This table gives the usual failures of each
check and their fix:

| Check | Failure | Fix |
|---|---|---|
| `Lint` | A style error or a type error. | For the style, run `uv run ruff check --fix . && uv run ruff format .`. For a type, run `uv run --locked mypy` and correct the code. |
| `Tests` | A test fails, or the coverage is under the threshold. | Run `uv run pytest --cov`. It names the failed test and gives the lines that no test runs. |
| `Tests` | The app catalogue does not follow the code, or a French text breaks a rule. | [Change a text](app.md#change-a-text). |
| `Docs` | The build gives a warning on a docstring, a page or a changed `schema.py`. | Run the `sphinx-build` command above and read the warning. |
| `Docs` or `Changelog` | A fault in a Mermaid diagram or version, a `Data-Version` trailer, or an entry of `CHANGELOG.md`. | The log names the fix. |
| `Docker build check` | The image does not build, or the container does not start, answer or warm up. | The log shows the build error or the log of the container. Run `docker build .` and correct the cause. |
| `Docker build check` | A browser test fails. | The log names the page and the fault. The artifact `browser-screenshots` of the run shows the pages. |

The docstring of `scripts/check_changelog.py` gives each rule of the changelog
check.

After a merge that changes a file of the image, `deploy.yml` runs the five checks
again, and a failure there stops the deploy. A failed push run of `ci.yml` does
not stop it. No check stops a data run.

## Upgrade Mermaid or Streamlit

Dependabot opens no pull request for a new major version of
`@mermaid-js/mermaid-cli`. To move Mermaid to another version:

1. Choose a mermaid-cli version that accepts the new Mermaid version:
   `npm view @mermaid-js/mermaid-cli@<version> dependencies.mermaid`.
2. Write the Mermaid version, as `X.Y.Z`, in `mermaid_version` of `docs/conf.py` and
   in `overrides.mermaid` of `scripts/mermaid/package.json`.
3. Write the mermaid-cli version in the same `package.json`.
4. Update the lockfile, and commit it with the three versions:
   `npm install --package-lock-only --ignore-scripts --prefix scripts/mermaid`.
5. Run the `Docs` commands above, then open the diagrams in the built pages. They
   must keep the layout and the look that `mermaid_init_config` in `docs/conf.py`
   sets.

Streamlit needs a read before the merge, because CI checks the text of the CSS of the
app and not its effect. Do it for each pull request that changes the version of
`streamlit` in `uv.lock`, also the weekly one of Dependabot. Read the
[release notes](https://docs.streamlit.io/develop/quick-reference/release-notes) of
each version after the old one, up to the new one. Look for a change to `st.html`, to
the `st-key-<key>` class, or to an element that the app styles
([Custom CSS](decisions/0005-pages-and-design.md#custom-css), record 0005).

### Try the known faults again

These faults come from Streamlit, or from plotly.js, the chart library that comes with
it. The app has no setting that corrects them. At the same upgrade,
[start the app](https://github.com/tryph0n/hybrid-tracker#run-locally) with the new
version and try each one, at the width given. Use only Tab, Shift+Tab, Enter, Space, the
arrows and Escape. When a fault has a link, read the issue first.

Take out of the table each fault that no longer happens. Before you send a report, search
the tracker again. After you send it, put its link in the table.

| Where | Fault | Report |
|---|---|---|
| Overview, 1280 px | "Collapse sidebar" shows only under the mouse, and Tab does not reach it. | [streamlit#18636](https://github.com/streamlit/streamlit/issues/18636) |
| Data and method, 1280 px | Go down with Tab to the last tables, then back with Shift+Tab: some links get the focus under the top bar, out of sight. | [streamlit#18634](https://github.com/streamlit/streamlit/issues/18634) |
| Overview, 1280 px | The focus ring is under 3:1, the contrast that WCAG 2.2 asks for. A link of the menu shows only a light background. | no report: Streamlit lists it in its [accessibility inventory](https://github.com/streamlit/streamlit/blob/develop/wiki/accessibility-theme.md) |
| Overview, a filter with chips | A chip has an `aria-label` and no role. See it in the HTML, not with the keys. | no report: axe asks for a check and gives no fault, and the "Remove" button of the chip has a name |
| Overview, a table, 1280 px | The buttons of the toolbar are invisible while they have the focus. | [streamlit#17337](https://github.com/streamlit/streamlit/issues/17337) |
| Overview, a table | The menu of a column header (sort, pin, hide) opens with the mouse only. | [streamlit#13332](https://github.com/streamlit/streamlit/issues/13332) |
| Overview, a table in full screen | Escape does not close it while the focus is in the grid, and Tab goes to controls behind it. | no report: Shift+Tab to "Close fullscreen", then Enter, closes it |
| Overview, a chart, dark theme | The focus ring of a chart button is a black line that does not show on the page. | [plotly.js#8280](https://github.com/plotly/plotly.js/issues/8280) |
| Data and method, table "Sources" | A link in a cell does not open. Enter and Space only show its text in a box, and Tab closes the box. | [streamlit#18635](https://github.com/streamlit/streamlit/issues/18635) |
| Geography, countries map | The button "Pan" has no `aria-pressed`, so a screen reader does not say that it is on. See it in the HTML. | no report: the button changes only what a drag with the mouse does |
| Overview, 390 px | The controls of the closed sidebar take the focus out of sight. | [streamlit#18637](https://github.com/streamlit/streamlit/issues/18637) |
| Overview, 390 px | Open the sidebar with Enter: the focus goes to the page under it, and Escape does not close it. | [streamlit#18638](https://github.com/streamlit/streamlit/issues/18638) |

Three parts of the app also wait for a change in Streamlit:

- The script that keeps the page on a section. Take the call of
  `src/app/section_links.py` out of `src/streamlit_app.py` and run
  `test_a_link_to_a_section_ends_on_it_when_the_tables_above_come_late` of
  `browser_tests/test_section_links.py`. If the test passes, Streamlit keeps the page on
  the section by itself: remove the script and the tests of its stop.
- The script that makes the charts print whole. Take the call of
  `print_charts.render()` out of `browser_tests/apps/print_charts_app.py` and run
  `test_a_chart_wider_than_the_paper_prints_with_its_last_bar` of
  `browser_tests/test_print_charts.py`. If it passes, Streamlit scales a wide chart by
  itself: remove each use of `print_charts` (the module, its call in
  `src/streamlit_app.py`, its entries in `src/start.py` and `tests/test_css.py`, its
  tests and test app, and the call and the asserts in the points map app and test).
  Its styles are in
  `frontend/lib/src/components/elements/PlotlyChart/styled-components.ts` of Streamlit
  (checked on 1.69.0). Also look for an issue on the limit in
  [streamlit#17727](https://github.com/streamlit/streamlit/pull/17727), which lists it as
  a "Known limitation".
- The component of the points map of Geography. `st.plotly_chart` makes a new map at each
  change of a filter ([streamlit#8882](https://github.com/streamlit/streamlit/issues/8882)),
  so the reader loses the zoom and the place. When a release has
  [streamlit#16052](https://github.com/streamlit/streamlit/pull/16052) or another fix, call
  `st.plotly_chart` in `draw_points_map` of `src/app/points_map.py`, with a `key`, and with
  `uirevision` in the layout of the figure. Compare the map with the boxes of
  [#842](https://github.com/tryph0n/hybrid-tracker/issues/842) and of
  [#877](https://github.com/tryph0n/hybrid-tracker/issues/877): the map must also go to
  the countries that the reader picks. If they pass, remove the component, its exception in
  [record 0005](decisions/0005-pages-and-design.md#accepted-exception-the-points-map) and
  the one in `tests/test_css.py`.

### Look at the points map and the printed charts in other browsers

The browser tests use Chromium only. For each pull request that changes the version of
`plotly` or `streamlit` in `uv.lock`, open the page Geography in Safari or Firefox, and on
a phone:

1. Zoom in, move the map, then change a filter. The map keeps its zoom and its place, and
   shows the new points.
2. Open the map with "Full screen" and close it with the same button. It fills the screen,
   then has its former size, zoom and place.
3. Touch or point at a point: its label shows.
4. Print the page. The title, the legend and the whole map are on one page. For this, the script
   gives its box the class `stPrintGraphic`, an internal name of Streamlit.
5. Print the page Overview, or save it as a PDF, in a window wider than the paper. The
   chart "Incidents per month" is whole: the last month, the legend and the number at the
   end of the longest bar. For this, the script `src/app/print_charts.py` gives each
   drawing layer of a chart a `viewBox`. Do this in Firefox too: its print preview shows
   the result, and the browser tests cover Chromium only.

## Protect main

The repository ruleset "Protect main" guards the default branch. It refuses a
direct push, a force-push and the deletion of `main`. A change reaches `main`
only through a pull request, merged by squash, with the required checks green.
It asks for no approval, because a person cannot approve their own pull
request. It has no bypass actor.

These jobs of `ci.yml` are required, by name:

| Check | What it proves |
|---|---|
| `Lint` | Ruff and the type check. |
| `Tests` | The app catalogue, the test suite and its coverage. |
| `Docs` | The docs build and the Mermaid diagrams. |
| `Changelog` | The data entries and the commit links. |
| `Docker build check` | The image builds, answers its health check and warms up from its snapshot with no network. Each page of the started container loads in a real browser with no fault. |

These checks are not required, on purpose:

- `Analyze (python)`, `Analyze (actions)` and `CodeQL` come from code scanning.
  A dynamic CodeQL run cannot be re-run, so a failed run could not be cleared.
- `docs/readthedocs.org:hybrid-tracker` is a commit status of an outside
  service. An outage there would block every merge. The `Docs` job builds the
  same pages with `-W`.
- The jobs of `data.yml` and `deploy.yml` do not run on a pull request, so they
  would wait for ever.

The strict policy is off: a pull request need not be up to date with `main`,
so Dependabot does not rebase its pull requests before each merge.

### Merge a fix when a required check is broken

With no bypass actor, a broken required check also blocks the pull request that
fixes it. Only a repository admin can lift the block, by turning the ruleset
off for the time of the fix:

1. Find the id: `gh api repos/tryph0n/hybrid-tracker/rulesets --jq '.[] | {id, name, enforcement}'`.
2. Disable it: `gh api -X PUT repos/tryph0n/hybrid-tracker/rulesets/<id> -f enforcement=disabled`.
   The method is `PUT`, not `PATCH`.
3. Merge the fix pull request by squash.
4. Enable it again at once: the same command with `-f enforcement=active`.
   Check the state: `gh api repos/tryph0n/hybrid-tracker/rulesets/<id> --jq '.enforcement, (.rules | map(.type))'`.
   The rules must still be `deletion`, `non_fast_forward`, `pull_request` and
   `required_status_checks`.
   If a rule is missing, apply the full ruleset body again (comment on
   [#47](https://github.com/tryph0n/hybrid-tracker/issues/47)).

While the ruleset is disabled, `main` accepts a direct push, a force-push and
a deletion: keep this time short.
