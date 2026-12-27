# High-level design

Once a day, the project downloads the new data of its sources on hybrid
incidents in Europe, builds one table of events from them, and publishes two
public datasets on Hugging Face. A dashboard and a static front page show the
dataset that holds the rows of every source.

Three other pages hold the detail: the [data dictionary](data-dictionary.md)
lists the columns, the [architecture page](architecture.md) shows how the code is
split, and the [maintainer guide](maintainer.md) gives the procedures.

How does the data get from the sources to the readers? Each arrow says what
moves:

```mermaid
flowchart TB
  accTitle: Data path, from the sources to the readers
  sources["Source datasets and reference files"]
  run["Daily data run on GitHub Actions"]
  subgraph stores["Hugging Face stores"]
    nc[("NonCommercial dataset<br>CC BY-NC 4.0")]
    raw[("Private raw store")]
    open[("Open dataset<br>CC BY 4.0")]
  end
  dashboard["Dashboard on Render"]
  front["Front page on GitHub Pages"]
  visitors["Visitors"]
  users["Data users"]
  sources -- "downloaded files" --> run
  run -- "rows of every source" --> nc
  run -- "downloaded files" --> raw
  run -- "rows under an open licence" --> open
  nc -- "published tables" --> dashboard
  nc -- "published tables" --> front
  nc -- "Parquet and CSV files" --> users
  open -- "Parquet and CSV files" --> users
  dashboard -- "maps, charts and filters" --> visitors
  front -- "one-page summary" --> visitors
```

## Sources

A source is a dataset that gives events or a context table. The registry
`SOURCES` in
[`src/tracker/sources/__init__.py`](https://github.com/tryph0n/hybrid-tracker/blob/main/src/tracker/sources/__init__.py)
holds the sources, for example `eodi`, `leiden`, `eurepoc`, `cedb`, `stanford` and
`euvsdisinfo`. A source has a kind: `live` is downloaded again each day, `static`
is a frozen snapshot. A source also has a table kind: `events` for event rows,
`context` for the Stanford table of interference by cell and day and the
EUvsDisinfo table of disinformation cases, which hold no event.

A reference is a file that the build reads to complete events. It gives no
event. The registry `REFERENCES` holds `geonames` (place names and
coordinates) and `misp_galaxy` (names and countries of threat groups).

Each entry has a licence family, `open` or `nc` (NonCommercial). The family
decides which published dataset holds the rows, because a NonCommercial source
cannot be merged into a CC BY table
([record 0003](decisions/0003-storage.md)). The licence of each source, and the
page that states it, are in [sources](sources.md).

## Runs

Four GitHub Actions workflows run the system:
[`ci.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/ci.yml)
checks the code,
[`data.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/data.yml)
refreshes and publishes the data,
[`deploy.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/deploy.yml)
publishes the image of the dashboard, and
[`pages.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/pages.yml)
builds the front page. This table gives the jobs of each run, and what the run
changes outside GitHub Actions:

| Run | Workflow | Jobs | What it changes |
| --- | --- | --- | --- |
| Pull request | `ci.yml` | Lint, Tests, Docs, Changelog and Docker build check | Nothing |
| Push to `main` | `ci.yml` | The same five jobs | Nothing |
| Push to `main` that changes a file of the image | `ci.yml` and `deploy.yml` | In `deploy.yml`: Checks (the five jobs of `ci.yml`), then Docker image and GitHub Pages at the same time, then Deploy to Render after Docker image | The image on Docker Hub, the dashboard and the front page |
| Daily, at 04:17 UTC | `data.yml` with the input `scheduled` | The jobs of the diagram below and Documented examples, then Close failure issue and Heartbeat | The three stores, the front page and the alert issues |
| Manual, on `main` | `data.yml` | The jobs of the diagram below and Documented examples, and Stanford history with the input `history` | The three stores, the front page and the source alert issues. It closes no failure issue and sends no ping, unless the input `scheduled` is true |
| Manual, on another branch | `data.yml` | Data, which fails because the raw store accepts only `main`, then Report failure | The failure issue |
| Front page, by hand on `main` | `pages.yml` | GitHub Pages | The front page |

A failed check stops `deploy.yml` before the image and the front page.

What does each job of the daily run pass to the next one?

```mermaid
flowchart TB
  accTitle: Daily run, the jobs on the path of the data
  scheduler["External scheduler, 04:17 UTC"]
  subgraph workflow["The data.yml workflow"]
    direction TB
    data["Data"]
    publish["Hugging Face publish"]
    alerts["Source alerts"]
    pages["GitHub Pages"]
    data -- "published tables" --> publish
    data -- "alerts file" --> alerts
    publish -- "NonCommercial dataset" --> pages
  end
  scheduler -- "starts the run" --> workflow
```

Data downloads the live sources, keeps the files in the raw store, builds the
tables from that store and checks each source. GitHub Pages waits for the
publish, because it builds the front page from the published dataset and not
from the files of the run.

Five more jobs of `data.yml` pass nothing to the jobs of the diagram:

| Job | When it runs | What it does |
| --- | --- | --- |
| Report failure | A job of the run failed or reached its time limit. | It opens the failure issue, or comments on the open one. |
| Close failure issue | The input `scheduled` is true, and no job of the run failed. | It closes the failure issue. |
| Heartbeat | The input `scheduled` is true, and Data, Hugging Face publish and Source alerts did not fail. It does not wait for GitHub Pages, Stanford history or Documented examples. | It pings a monitor, which alerts the owner when no ping arrives. |
| Stanford history | The input `history` is true, on `main`, after Data. | It adds the older days of the Stanford table to the raw store. The next data run publishes them. |
| Documented examples | On `main`, at the start of the run. | It runs each example of [Load the data](load-the-data.md) on the public datasets, as the run before published them. |

`data.yml` has no `schedule` trigger, because GitHub does not start such a run
on time: "The `schedule` event can be delayed during periods of high loads of
GitHub Actions workflow runs"
([GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)).
The daily runs of 2026-11-24 to 2026-11-30 started between 13:08 and 15:35 UTC
for a cron of 04:17 UTC. An external scheduler now sends the dispatch call on
time, with the input `scheduled` set to true, and a late GitHub tick would
start a second run each day.

Runs of one concurrency group go one at a time, and a new run never cancels the
one that runs:

- `data`: a daily run and a manual run must not publish, tag and write the
  quality table together.
- `deploy`: a second push waits until the deploy of the first one ends.
- `pages`: the front page has one deploy at a time, whichever run starts it. No
  waiting job is dropped, because a cancelled job of a data run would open the
  failure issue.
- `ci.yml` has one group for each branch and each caller, so a pull request
  never holds back a run of `main`.

## Stores and published datasets

The data lives in three Hugging Face stores
([record 0003](decisions/0003-storage.md)):

- a private raw store, with no licence, because it holds third-party payloads
  that the project does not republish: each payload as fetched, and the clean
  table of each source;
- a public open dataset under CC BY 4.0;
- a public NonCommercial dataset under CC BY-NC 4.0. It holds the rows of both
  families, and the open dataset holds the `open` rows only.

There are two public datasets because "A source under a NonCommercial licence
cannot be merged into a CC BY table, so the public data is split in two
datasets." Raw payloads are kept as fetched, so that a mapping fix can be
replayed and an upstream edit leaves a trace.

A schema change creates a version tag on the datasets. A tag is never moved
or recreated, because a reader who pins a tag must get the same data. The
columns are in the [data dictionary](data-dictionary.md).

## App, front page and docs

The dashboard is a Streamlit app in a Docker image, on Render. When a push to
`main` changes a file of the image,
[`deploy.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/deploy.yml)
builds the image, scans it, pushes it to Docker Hub and calls the deploy hook of
Render.

The dashboard reads the NonCommercial dataset on the Hub: the events, the
quality table, the threat groups and the GNSS interference layer. It reads the
revision `main` by default, so new data needs no deploy. After one hour, it
reads the dataset again in the background and shows the data that it has in the
meantime. When the Hub cannot be read, it keeps the data of its last good read.
When it has none, it reads the snapshot of the events that the image holds. The
footer says which data the page shows. [Dashboard data](app.md#dashboard-data)
gives the files that the app reads and the variables that change them.

A free Render service stops after 15 minutes without traffic and takes about one
minute to restart ([record 0005](decisions/0005-pages-and-design.md)). The
[front page](https://tryph0n.github.io/hybrid-tracker/) is static, so it opens
at once while the dashboard restarts.
[`pages.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/pages.yml)
builds the front page from the NonCommercial dataset on the Hub.

The docs are the `docs/` folder. Read the Docs builds them with Sphinx, and the
API pages come from the docstrings. Read the Docs also builds each pull request,
and the Docs job builds the same pages with warnings as errors, so a broken page
fails before the merge.

## Alerts

Three signals tell the owner that the data does not refresh:

- a failed data run opens an issue;
- a heartbeat monitor sends an alert when no ping of a daily run arrives, also
  when the run never started;
- a source with a problem in the quality check gets its own issue.

The section [Alerts](maintainer.md#alerts) of the maintainer guide gives the
action for each one.

## Trust boundaries and permissions

A job gets `contents: read` by default, in each workflow file. This table lists
the jobs that set other permissions, which replace the default:

| Job | Permissions | Why |
| --- | --- | --- |
| Data | `contents: read`, `id-token: write` | The raw store signs in with the OIDC token of the run. |
| Stanford history | `contents: read`, `id-token: write` | The same, for the history. |
| Hugging Face publish | `contents: read`, `id-token: write` | The publisher signs in with the OIDC token of the run. |
| GitHub Pages | `contents: read`, `pages: write`, `id-token: write` | It deploys the front page to GitHub Pages, which checks the OIDC token of the run. |
| Coverage figure | `contents: read`, `actions: read` | It lists the runs of `ci.yml` and downloads the coverage figure of the last successful push run on `main`. The jobs that call `pages.yml` allow `actions: read` for it. |
| Source alerts | `contents: read`, `issues: write` | It opens, comments on or closes the source alert issues. |
| Report failure | `issues: write` | It opens or comments on the failure issue. |
| Close failure issue | `issues: write` | It closes the failure issue. |
| Docker image | `contents: read`, `id-token: write`, `attestations: write`, `artifact-metadata: write` | The attestation of the build provenance is signed with the OIDC token of the run. |
| Deploy to Render | none | It has no checkout and calls no GitHub API: it calls the deploy hook with a secret. |

Lint, Tests, Docs, Changelog, Docker build check, Checks, Heartbeat and
Documented examples keep the default. A test compares this section with the
workflow files, so a change of the permissions of one job fails until the table
follows.

Access to the stores is keyless. Each store has a Trusted Publisher with the
repository `tryph0n/hybrid-tracker`, the branch `main` and the workflow
`data.yml`, and it accepts a token only when these claims match exactly
([record 0003](decisions/0003-storage.md)). A pull request from a fork gets no
repository secrets and a read-only token
([GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)).

The external scheduler that starts the daily run is outside this repository. It
holds a GitHub token with the repository permission "Actions: write" on this
repository only, because the dispatch call needs it and nothing more
([GitHub REST](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens)).

The repository secrets are `DOCKERHUB_TOKEN`, `RENDER_DEPLOY_HOOK_URL`,
`EUVSDISINFO_API_URL`, `EUVSDISINFO_API_KEY` and `HEARTBEAT_URL`, and the
repository variable is `DOCKER_IMAGE`. The section
[Settings](maintainer.md#settings) of the maintainer guide says what each one
holds. The two datasets, the docs, the dashboard and the front page are public
and need no credential to read.

## Main decisions

Each record holds the reason and the alternatives rejected.

- [Record 0001](decisions/0001-record-decisions.md): each decision of service,
  storage or framework gets a short record, so that a later reader can tell when
  its reason no longer holds.
- [Record 0002](decisions/0002-schema-v2.md): schema v2 keeps every in-scope
  event whatever its attribution, and a state link is a statement of a source,
  never an inference.
- [Record 0003](decisions/0003-storage.md): three Hugging Face stores, two
  licence families and keyless access through Trusted Publishers.
- [Record 0004](decisions/0004-deduplication.md): rows of different sources
  that match make a cluster, which counts as one incident.
- [Record 0005](decisions/0005-pages-and-design.md): Streamlit stays the front
  end, with the design and wording rules for the pages.
- [Record 0008](decisions/0008-no-news-pipeline.md): the project builds no news
  pipeline, so new events come only from the event sources of the registry.
- [Record 0009](decisions/0009-api.md): the project runs no API of its own, because
  the published datasets already serve the readers.

No record gives the reason for the hosts (Render, Docker Hub, GitHub Pages, the
heartbeat monitor and Read the Docs).
