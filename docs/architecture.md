# Architecture

The code is one Python package, `src/tracker/`, and one Streamlit app,
`src/app/`, which is the dashboard. The package also writes the front page, a
static page on GitHub Pages. Read here how the code is split and where to make a
change. The [high-level design](high-level-design.md) shows the system around it,
and the [API reference](autoapi/tracker/index.rst) describes each module of the
package.

## Layers

Each module of the package belongs to one of six layers, and the dashboard is a
seventh. In which order do the layers build on each other?

<!-- layers: start -->

```mermaid
flowchart TB
  accTitle: Layers of the code, and the main chain of imports
  dashboard["Dashboard<br>pages and filters"]
  cli["Command line<br>the tracker command"]
  display["Display<br>texts, tables and charts"]
  run["Data run<br>from the ingest to the alerts"]
  registry["Registry<br>list of the sources"]
  adapters["Adapters<br>download and map each source"]
  kernel["Kernel<br>schema, stores, shared code"]
  dashboard --> display
  cli --> display
  cli --> run
  display --> registry
  run --> registry
  registry --> adapters
  adapters --> kernel
  classDef default fill:transparent,stroke:#888888
```

<!-- layers: end -->

An arrow means: may import. The diagram shows only the main chain, and the table
below gives the other allowed imports. The display and the dashboard reach the
adapters only through the registry. The modules of one layer may also import each
other.

The display and the data run never import each other: the data run publishes the
tables, and the display reads the published tables. This table gives the files
of each layer, as paths in `src/tracker/` except for the dashboard:

| Layer | What it holds | May import |
| --- | --- | --- |
| Dashboard | `src/app/`, `src/streamlit_app.py` and `src/start.py` | Display, Registry, Kernel |
| Command line | `cli.py` | Display, Data run, Registry, Adapters, Kernel |
| Display | `display/` | Registry, Kernel |
| Data run | `pipeline/` | Registry, Adapters, Kernel |
| Registry | `sources/__init__.py`, the list of the sources and the reference files | Adapters, Kernel |
| Adapters | The other modules of `sources/`, and `reference/` | Kernel |
| Kernel | The other modules directly in `src/tracker/`, for example `schema.py` and `store.py` | No other layer |

[`tests/test_layers.py`](https://github.com/tryph0n/hybrid-tracker/blob/main/tests/test_layers.py)
fails on an import that the table does not allow. A new folder, or a new module
directly in `src/tracker/`, also fails until that file gives it a layer.

The dashboard does not import the data run or the command line, because the app
image must not load DuckDB. It has one exception to the rule on the adapters: a
module of `src/app/source_texts/` may import the adapter of the source that it
describes, to read a value that the code sets, for example a file address. The
same tests refuse an import of the dashboard or of Streamlit in the package,
because the front page is built where Streamlit is not installed.

## Codemap

The package has these parts:

- `src/tracker/cli.py`: the `tracker` command and its subcommands.
- `src/tracker/sources/`: the download and the mapping of each source.
- `src/tracker/reference/`: the place names and the threat groups, and the tables
  that the scripts write.
- `src/tracker/pipeline/`: the ingest, the build, the quality check, the publish
  and the alerts.
- `src/tracker/display/`: the texts, tables and charts of the dashboard and of the
  front page, with no Streamlit code, and the front page itself.
- `src/tracker/locales/`: the French translation, and the dates and numbers of
  each language.
- `src/tracker/schema.py`: the columns of the published tables. The other kernel
  modules are next to it.

The rest of the repository holds the app, the inputs of the build, the scripts
and the tests:

- `src/app/`: the pages and the filters of the dashboard. `src/streamlit_app.py`
  draws the navigation and the filters around each page, and `src/start.py` starts
  the app in the image.
- `src/static/`: the files that the browser fetches from the app, such as the
  fonts and the map shapes.
- `sql/`: the queries of the build, run in the order of their names.
- `curation/`: the corrections made by hand, such as the events to merge.
- `cards/`: the list of versions in the card of each dataset.
- `scripts/`: the scripts that make files of the repository, such as the map
  shapes, and the checks of the CI.
- `tests/` and `browser_tests/`: the unit tests, and the tests in a browser with
  the script that records the dashboard.

## Commands of the data run

Some jobs of [`data.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/data.yml)
run a `tracker` command. The job GitHub Pages is in its own file,
[`pages.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/pages.yml).
The high-level design says [when each job runs](high-level-design.md#runs) and
[what each store holds](high-level-design.md#stores-and-published-datasets). This
table gives these jobs and the modules behind each command, as paths in
`src/tracker/`:

| Job | Command | Modules | What it writes |
| --- | --- | --- | --- |
| Data | `tracker ingest` | `pipeline/ingest.py`, `sources/`, `reference/` | The downloaded files and the clean tables, in the raw store |
| Data | `tracker build` | `pipeline/build.py`, `pipeline/dedup.py`, `pipeline/gnss_layer.py`, `sources/`, `reference/` | The tables of each dataset, in the folder `build/` |
| Data | `tracker quality` | `pipeline/quality.py` | The quality table, in the raw store and in `build/`, and `build/alerts.json` |
| Hugging Face publish | `tracker publish` | `pipeline/publish.py`, `pipeline/card.py` | The files, the card and the version tag of each dataset |
| GitHub Pages | `tracker site` | `display/hub.py`, `display/site.py`, `display/site_charts.py` | The front page, in the folder `site/` |
| Source alerts | `tracker alerts` | `pipeline/alerts.py` | The alert issues of the sources |
| Stanford history | `tracker history` | `sources/stanford.py` | The older days of the Stanford table, in the raw store |

The job Data keeps `build/` as an artifact, which Hugging Face publish and Source
alerts download. `quality`, `publish` and `history` also write a section of the
run summary. `ingest` and `build` write one only when a source fails or when data
is left out. No job runs `tracker rebuild`, which writes the clean tables again
from the files of the raw store.

## Display package

The dashboard and the front page are two front ends on `src/tracker/display/`.
They share the filtered tables (`views.py`), the texts (`texts.py`), the
languages (`i18n.py`), the colours (`design.py`, with the helpers of `colours.py`)
and the charts (`charts.py`), so check both when you change one of these. `src/app/` adds what needs Streamlit:
the pages, the widgets and the caches. It draws each chart with `st.plotly_chart`, except
the points map: `points_map.py` sends the figure to a script, `points_map.js`, which
changes the same map in the page when a filter changes. Python decides the points, the
basemap, the texts and the box of the picked countries. The script draws them, and gives
back what the reader changed on the map: the zoom, the place and the hidden entries of the
legend. When the picked countries change, it shows their box instead of the former place.
`site.py` writes the front page, and `site_charts.py` draws its charts in the light and
the dark theme.

`hub.py` reads the published dataset. `FAMILY = "nc"` selects the NonCommercial
one, which holds the rows of every source. Each front end has its own read:

- The dashboard calls `load_published`: the Hugging Face Hub, then the last good
  read, then the snapshot that the image holds. `src/app/cache.py` keeps the
  result for one hour, and the last good read.
- The front page calls `read_exact`: the Hub, or an error. A page built from an
  older copy would show old data as new.

Some modules name files that a script writes. The script puts the files that the
browser fetches in `src/static/`, and their names in a JSON table in
`src/tracker/reference/`:

| Module in `src/tracker/` | Script | Files for the browser |
| --- | --- | --- |
| `display/basemap_files.py` | `scripts/make_basemap_styles.py` | The style of the basemap, for each theme and language |
| `display/country_map.py` | `scripts/cut_country_map.py` | The shapes of the countries |
| `display/country_map.py` | `scripts/make_country_outline.py` | The empty outline that Plotly fetches for the countries map |
| `gnss_cells.py` | `scripts/make_gnss_cells.py` | The shapes of the GNSS interference cells of both sizes, and the table from each small cell to its larger cell |

The plotly.js file of the points map has a module and no script:
`display/plotly_file.py` gives its name and writes it in `src/static/` from the
installed `plotly` package. It is not in the repository.

`gnss_cells.py` is in the kernel, because the data run and the display both read
its table. See when to run each script in
[Refresh the map files](app.md#refresh-the-map-files).
