# Europe Hybrid Incidents Tracker

Maps and charts of drone incidents, sabotage, cyber incidents and other events
in Europe since 2022, as open and NonCommercial datasets record them.

[![ci](https://github.com/tryph0n/hybrid-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/tryph0n/hybrid-tracker/actions/workflows/ci.yml)
[![data](https://github.com/tryph0n/hybrid-tracker/actions/workflows/data.yml/badge.svg)](https://github.com/tryph0n/hybrid-tracker/actions/workflows/data.yml)
[![docs](https://readthedocs.org/projects/hybrid-tracker/badge/?version=latest)](https://hybrid-tracker.readthedocs.io/en/latest/)
[![coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Ftryph0n.github.io%2Fhybrid-tracker%2Fbadges%2Fcoverage.json)](https://github.com/tryph0n/hybrid-tracker/actions/workflows/ci.yml)
[![code licence: Apache 2.0](https://img.shields.io/badge/code%20licence-Apache%202.0-blue)](https://github.com/tryph0n/hybrid-tracker/blob/main/LICENSE)
[![open dataset: CC BY 4.0](https://img.shields.io/badge/open%20dataset-CC%20BY%204.0-blue)](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents)
[![NonCommercial dataset: CC BY-NC 4.0](https://img.shields.io/badge/NonCommercial%20dataset-CC%20BY--NC%204.0-blue)](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc)

Front page: [tryph0n.github.io/hybrid-tracker](https://tryph0n.github.io/hybrid-tracker/),
with the maps and charts and the link to the dashboard.

![The page Geography of the dashboard: the filter Period changes to the last 90 days, and the counts and the points of the map change with it](docs/img/dashboard.gif)

[Watch the video](https://hybrid-tracker.readthedocs.io/en/latest/dashboard-video.html)
(half a minute, no sound) to see two filters on two pages. Map:
[OpenFreeMap](https://openfreemap.org) [© OpenMapTiles](https://openmaptiles.org/),
with data from [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

The project is a daily data pipeline, two public datasets and a dashboard. It
records what each source states, and it holds to these rules:

- **One schema.** Each event source is mapped to the same
  [columns](https://hybrid-tracker.readthedocs.io/en/latest/data-dictionary.html),
  and every row is checked before it is published. An unknown label of a source
  stops its refresh.
- **No inferred attribution.** A reported incident, a confirmed one and an
  attribution stay apart. A link between an event and a state is the statement
  of a source, never an inference of the project, and `attributed_by` names
  who made it ([record 0002](https://hybrid-tracker.readthedocs.io/en/latest/decisions/0002-schema-v2.html)).
- **Two datasets, split by licence.** The rows of a NonCommercial source go to
  the NonCommercial dataset only. The code makes the split, and tests check it
  ([record 0003](https://hybrid-tracker.readthedocs.io/en/latest/decisions/0003-storage.html)).
- **One incident, counted once across sources.** Rows of different sources that
  record one incident are joined. Rows of one source are not, except rows of the
  Cyber Events Database, which a person joins by hand. The match rule was
  measured on a labelled sample of 130 pairs of EODI and Leiden rows from late
  2025. Alone, it joins 30 pairs, 19 of them right, and finds 19 of the 22 true
  matches. With the corrections by hand, it finds all 11 Leiden rows that have a
  match, with no wrong join. These figures are a best case, because the same
  sample set the thresholds and the corrections, and they do not cover the
  other sources
  ([record 0004](https://hybrid-tracker.readthedocs.io/en/latest/decisions/0004-deduplication.html)).
- **Versions and traces.** A schema change gets a version tag that is never
  moved. Each file that a source serves is kept in a private store, with its
  SHA-256, so that a mapping fix can be replayed
  ([stores](https://hybrid-tracker.readthedocs.io/en/latest/high-level-design.html#stores-and-published-datasets)).
- **A daily run that reports its failures.** A source that fails keeps its last
  data, and the other sources go on. Each source with a problem in the quality
  check, for example no successful download for more than three days, gets its
  own [alert issue](https://hybrid-tracker.readthedocs.io/en/latest/operations.html#alerts).

## Where each part is

- Data: [sam-bot/europe-hybrid-incidents](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents)
  on Hugging Face (CC BY 4.0), and
  [sam-bot/europe-hybrid-incidents-nc](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc)
  (NonCommercial, CC BY-NC 4.0).
- Documentation: [hybrid-tracker.readthedocs.io](https://hybrid-tracker.readthedocs.io/):
  [high-level design](https://hybrid-tracker.readthedocs.io/en/latest/high-level-design.html),
  data dictionary, architecture, maintainer guide, API.
- Code: [github.com/tryph0n/hybrid-tracker](https://github.com/tryph0n/hybrid-tracker),
  Apache 2.0.

## Data

The events come from the event sources, all with the same columns. Stanford gives a
context table, in the NonCommercial dataset only. EUvsDisinfo gives a context table of
disinformation cases, one row per case, with no event, in both datasets.

| Source | Content | Updates | Licence |
|---|---|---|---|
| [European Observatory of Drone Incidents](https://droneobservatory.eu) | Drone incidents in Europe | Daily refresh | CC BY 4.0 |
| [Russian Operations Against Europe Dataset, 2022-2025](https://doi.org/10.7910/DVN/TQ0FMQ) | Operations that the author of the dataset judges Russian | Frozen snapshot | CC BY 4.0 |
| [EuRepoC, Global Dataset of Cyber Incidents](https://doi.org/10.5281/zenodo.14965395) | Cyber incidents with a European target since 2022, and the cyber campaigns that began earlier and were still active in 2022, in the NonCommercial dataset only | Frozen snapshot | CC BY-NC 4.0 |
| [University of Maryland, Cyber Events Database](https://cybereventsdatabase.org) | Cyber events with a European target since 2022, in the NonCommercial dataset only | Monthly refresh | Non-commercial use, by written permission of 2 December 2026 |
| [Stanford GNSS interference](https://rfi.stanford.edu) | Daily share of aircraft with a low navigation integrity category, by H3 cell (a context table, in the NonCommercial dataset only). Source: Stanford GPS Lab, rfi.stanford.edu. | Daily refresh | CC BY-NC 4.0 |
| [EUvsDisinfo, Disinfo Database](https://euvsdisinfo.eu/) | Cases of pro-Kremlin disinformation that EUvsDisinfo records since 2022, one row per case (a context table, not events; the countries are those that the claim is about). Source: EUvsDisinfo, East StratCom Task Force of the EEAS. | Daily refresh | Reuse authorised with acknowledgement of the source (EEAS legal notice) |

Each day at 04:17 UTC, the pipeline downloads each daily source again, checks every row
and publishes the two datasets. The dashboard then reads the new version by itself. The
[high-level design](https://hybrid-tracker.readthedocs.io/en/latest/high-level-design.html#runs)
lists each run and what it changes.

## How it is built

Python 3.13, with pandas, DuckDB, Streamlit, Plotly, huggingface_hub,
RapidFuzz, h3, pycountry, openpyxl and brotli at run time, each pinned to an
exact version in `pyproject.toml`, with the lockfile `uv.lock`.

How does the data get from the sources to the readers? Each arrow says what
moves:

```mermaid
%%{init: {"layout": "dagre"}}%%
%% The default layout of Mermaid 12 draws an arrow over the title "Hugging Face".
flowchart TB
  accTitle: Data path, from the sources to the readers
  accDescr {
    The daily data run downloads the source datasets and the reference files. It
    writes the files and the clean tables to a private raw store on Hugging Face,
    and reads the clean tables and the reference files from it. It publishes the
    rows of every source in the NonCommercial dataset, and the rows under an open
    licence in the open dataset. The dashboard and the front page read the
    NonCommercial dataset and show it to the visitors. Data users download the
    files of the two datasets.
  }
  sources["Source datasets<br>and reference files"]
  run["Daily data run on GitHub Actions"]
  subgraph stores["Hugging Face"]
    nc[("NonCommercial<br>dataset<br>CC BY-NC 4.0")]
    open[("Open dataset<br>CC BY 4.0")]
    raw[("Private raw store")]
  end
  dashboard["Dashboard<br>on Render"]
  front["Front page<br>on GitHub Pages"]
  visitors["Visitors"]
  users["Data users"]
  sources -- "downloaded files" --> run
  run -- "rows of<br>every source" --> nc
  run -- "rows under an<br>open licence" --> open
  run -- "files and<br>clean tables" --> raw
  raw -- "clean tables and<br>reference files" --> run
  nc -- "published tables" --> dashboard
  nc -- "published tables" --> front
  nc -- "Parquet and<br>CSV files" --> users
  open -- "Parquet and<br>CSV files" --> users
  dashboard -- "maps, charts and filters" --> visitors
  front -- "one-page summary" --> visitors
  classDef default fill:transparent,stroke:#888888
  style stores fill:transparent,stroke:#888888
```

The five required checks of a pull request are `Lint`, `Tests`, `Docs`,
`Changelog` and `Docker build check`
([Protect main](https://hybrid-tracker.readthedocs.io/en/latest/checks.html#protect-main)).

I take every design decision. AI agents, in a workflow that I designed, write the issues with me, then the code, the tests and the documents. I read each issue, and I review each pull request before it merges. A separate verifier agent checks each commit against its issue, and a corrector fixes what it finds. The five required checks must pass before the squash merge.

The [case study](https://hybrid-tracker.readthedocs.io/en/latest/case-study.html) gives the hardest choice of the project and what each trade-off cost.

More detail:
[high-level design](https://hybrid-tracker.readthedocs.io/en/latest/high-level-design.html),
[architecture](https://hybrid-tracker.readthedocs.io/en/latest/architecture.html),
[decision records](https://hybrid-tracker.readthedocs.io/en/latest/decisions/index.html),
[maintainer guide](https://hybrid-tracker.readthedocs.io/en/latest/maintainer.html)
and [permissions](https://hybrid-tracker.readthedocs.io/en/latest/permissions.html)
of the sources.

The static front page on GitHub Pages is built from the NonCommercial dataset: after
each data run, after a merge that changes a file of the dashboard image, or by hand.

Planned, not built yet: an adapter for
each source that gives its permission
([#97](https://github.com/tryph0n/hybrid-tracker/issues/97)).
All open
work is in the [milestones](https://github.com/tryph0n/hybrid-tracker/milestones).

## Reading the data

A reported incident is not a confirmed one, and a confirmed one is not an
attribution. The section
[Reading the data](https://hybrid-tracker.readthedocs.io/en/latest/data-dictionary.html#reading-the-data)
of the data dictionary gives the fields that keep these questions apart, the
version of the data and the known limits.

## Run locally

With Docker:

```bash
docker run -p 8501:8501 sambot961/hybrid-tracker
```

Then open http://localhost:8501.

With Python 3.13:

```bash
uv sync --locked --no-dev
uv run --no-dev streamlit run src/streamlit_app.py
```

## Contributing

Issues are welcome. Pull requests are not accepted: each change starts from an issue that I decide, and goes through the workflow above.

To report a wrong mapping, such as a category, a country or a status that does
not match the source, [open an issue](https://github.com/tryph0n/hybrid-tracker/issues).
Report an error in the source data to that source. For a daily source, the
next refresh brings the fix. A frozen snapshot changes only with a new version
of the source.

To report a vulnerability, read the [security policy](https://github.com/tryph0n/hybrid-tracker/blob/main/SECURITY.md).

## Licence and credits

Code: Copyright 2026 Samy Antoine SAAD, licensed under the Apache License,
Version 2.0 (see [LICENSE](https://github.com/tryph0n/hybrid-tracker/blob/main/LICENSE)).

The preview image `src/static/preview.png` is not under the licence of the code:
it shows data of the NonCommercial dataset, so it is under CC BY-NC 4.0
([credits](https://github.com/tryph0n/hybrid-tracker/blob/main/src/static/NOTICE.txt)).

Data in the two public datasets: derived from the sources below and distributed
under their licences (CC BY 4.0, or CC BY-NC 4.0 for the NonCommercial dataset;
the Cyber Events Database is in the NonCommercial dataset by written
permission). Changes: the events of each source are mapped to one schema; the
disinformation cases of EUvsDisinfo keep only the id, the day, the countries that
the claim is about, the title and the link; the GNSS interference table of
Stanford keeps only the cells whose centre is in the area of the project, leaves
out a row with no aircraft, renames the columns and adds `low_quality_percent`.
Reuse
must credit the original sources:

- Lucas Alaniz Pintos, European Observatory of Drone Incidents (EODI): drone
  incidents in Europe. CC BY 4.0.
- Bart Schuurman, Russian Operations Against Europe Dataset, 2022-2025, Harvard
  Dataverse, V4. CC BY 4.0.
- Zettl-Schabath, K., Bund, J., Müller, M., Borrett, C., Hemmelskamp, J.,
  Alibegovic, A., Bajra, E., Jazxhi, A., Kellenter, E., Sachs, A., & Shelley, C.
  (2025). Global Dataset of Cyber Incidents (Version 1.3.2) [Dataset]. European
  Repository of Cyber Incidents. https://doi.org/10.5281/zenodo.14965395. CC BY-NC
  4.0.
- University of Maryland, Center for Governance of Technology and Systems (GoTech),
  Cyber Events Database, https://cybereventsdatabase.org. Cite: Harry, C., &
  Gallagher, N. (2018). Classifying cyber events. Journal of Information
  Warfare, 17(3), 17-31. Non-commercial use, by written permission of 2
  December 2026.
- Source: Stanford GPS Lab, rfi.stanford.edu. CC BY-NC 4.0.
- EUvsDisinfo, Disinfo Database, a project of the East StratCom Task Force of the
  European External Action Service (EEAS),
  https://euvsdisinfo.eu/disinformation-cases/. Reuse authorised with
  acknowledgement of the source (EEAS legal notice).

Approximate coordinates: an event with `geo_precision` `place`, no coordinates, a
place that reads "Name, Country" and one country code gets the coordinates of the
town of that name in that country, with `geo_precision` `place`. When no town
matches, `lat` and `lon` stay empty. An event with only a region gets no
coordinates. The town centre comes from GeoNames, which is not an event source.
Changes: the file is filtered to populated places with
at least 500 inhabitants (`cities500`), and matched to events by name and country. Reuse must credit it:

- GeoNames, https://www.geonames.org: place names and coordinates, filtered to
  populated places. Provided as is, without warranty. CC BY 4.0
  ([licence](https://creativecommons.org/licenses/by/4.0/)).

Threat groups: both datasets have a `threat_actors` table (the NonCommercial one from 2.11.0) that turns the
names of a threat group into one canonical name and a country of origin. It
comes from the MISP galaxy threat-actor cluster at a pinned commit (dual
licence: CC0 1.0 or BSD 2-clause, used here under CC0 1.0). Changes: the cluster
is reduced to one row per group, and `curation/actors.csv` adds a country to
groups that the cluster leaves without one, each with two public pages and
their exact words (the card of the dataset lists them). The
country is the origin of the group, not proof of state sponsorship. Credit:

- MISP galaxy (MISP Project / CIRCL), threat-actor cluster: names, aliases and
  countries of threat groups, https://github.com/MISP/misp-galaxy. CC0 1.0
  ([licence](https://creativecommons.org/publicdomain/zero/1.0/)).
