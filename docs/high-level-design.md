# High-level design

Languages: [English](https://hybrid-tracker.readthedocs.io/en/latest/high-level-design.html)
and [Français](https://hybrid-tracker.readthedocs.io/fr/latest/high-level-design.html).

This page shows how the parts of the system fit and why they are built so. It
gives the reasons that a decision record or the maintainer guide holds, and it
links them. For the detail, it links the generated [architecture page](architecture.md),
the [data dictionary](data-dictionary.md), the [maintainer guide](maintainer.md)
and the [decision records](decisions/index.md), and it copies none of their tables.

A part that is not yet built is marked "planned", with its ticket.

````{only} lang_en
```mermaid
flowchart LR
  sources("Sources and references")
  pipeline["Pipeline (GitHub Actions)"]
  raw[("Private raw store")]
  open[("Open dataset, CC BY 4.0")]
  nc[("NonCommercial dataset, CC BY-NC 4.0")]
  image("Docker image on Docker Hub")
  render("App on Render")
  docs("Docs on Read the Docs")
  pages("Front page on GitHub Pages")
  alerts("Alerts to the owner")
  sources --> pipeline
  pipeline <--> raw
  pipeline --> open
  pipeline --> nc
  pipeline --> image
  image --> render
  nc --> render
  pipeline --> pages
  pipeline --> alerts
  repo("GitHub repository") --> docs
```
````

````{only} lang_fr
% translates: 0766e6c2daca
```mermaid
flowchart LR
  sources("Sources et références")
  pipeline["Pipeline (GitHub Actions)"]
  raw[("Stockage brut privé")]
  open[("Jeu de données ouvert, CC BY 4.0")]
  nc[("Jeu de données non commercial, CC BY-NC 4.0")]
  image("Image Docker sur Docker Hub")
  render("Application sur Render")
  docs("Documentation sur Read the Docs")
  pages("Page d'accueil sur GitHub Pages")
  alerts("Alertes au propriétaire")
  sources --> pipeline
  pipeline <--> raw
  pipeline --> open
  pipeline --> nc
  pipeline --> image
  image --> render
  nc --> render
  pipeline --> pages
  pipeline --> alerts
  repo("Dépôt GitHub") --> docs
```
````

## Sources

A source is a dataset that gives events. The registry `SOURCES` in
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
page that states it, are in [sources](sources.md); the source table of the
[architecture page](architecture.md) lists them as the code has them.

## Pipeline and schedule

Three workflows run the system:
[`ci.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/ci.yml)
checks the code,
[`data.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/data.yml)
refreshes and publishes the data, and
[`deploy.yml`](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/deploy.yml)
publishes and deploys the image. The [architecture page](architecture.md) shows
the job graph and the condition of each job. The runs are:

- A pull request run (`ci.yml`): Lint, Tests, Docs, Changelog and Docker build
  check. It refreshes no data, publishes nothing and deploys nothing.
- A push to `main`: `ci.yml` runs all its jobs, the Docker build check included. When the push changes a file of
  the image, `deploy.yml` also runs: Checks (a call of `ci.yml`), then Docker
  image and Deploy to Render, once the variable and the secret of each are set.
  A failed check stops the deploy.
- The daily run (`data.yml`): an external scheduler starts it at 04:17 UTC with
  a dispatch call that sets the input `scheduled` to true. It runs Data, then
  Hugging Face publish, GitHub Pages, Source alerts, Close failure issue and
  Heartbeat. Report failure runs on a failure. GitHub Pages deploys the static
  front page and checks that its two pages answer; no job changes a file of the
  repository.
- A manual run of `data.yml` on `main`: as the daily run, except that it never
  runs Close failure issue or Heartbeat, because the input `scheduled` is false
  by default. A manual run with `scheduled` true is the way to start a missed
  daily run. With the `history` input set, it also runs Stanford history.
- A manual run of `data.yml` on another branch: Data starts, but the raw store
  refuses its token, because the `branch` claim is not `main`. Hugging Face
  publish, GitHub Pages and Source alerts need the branch `main`, so they do
  not run. Report failure runs on a failure.

`data.yml` has no `schedule` trigger, because GitHub does not start such a run
on time: "The `schedule` event can be delayed during periods of high loads of
GitHub Actions workflow runs"
([GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)).
The daily runs of 2026-11-24 to 2026-11-30 started between 13:08 and 15:35 UTC
for a cron of 04:17 UTC. The external scheduler sends the dispatch call on
time, and a late GitHub tick would also start a second run each day.

Only one run of a concurrency group goes at a time, and no run cancels another.
`data.yml` has the group `data`, because the daily run and a manual run
must not publish, tag and write the quality table together. `deploy.yml` has the
group `deploy`. `ci.yml` has one group for each branch and each caller, so a
pull request never holds back a run of `main`.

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

## App and docs

The dashboard is a Streamlit app in a Docker image. The pipeline pushes the
image to Docker Hub and tells Render to deploy it. The app reads
`events.parquet` of the NonCommercial dataset, at a revision that defaults to
`main`. After one hour, it reads the file again in the background and shows
the data that it has in the meantime. When the Hub cannot be read, it keeps
the data of its last good read, or reads a snapshot that the image build
bundles when it has none, and the footer says which (section
[Dashboard data](maintainer.md#dashboard-data) of the maintainer guide). A free
Render service stops after 15 minutes without traffic and takes about one
minute to restart ([record 0005](decisions/0005-pages-and-design.md)).

The docs are the `docs/` folder. Read the Docs builds them with Sphinx. The API
pages come from the docstrings, and the architecture page comes from the code
([`scripts/architecture.py`](https://github.com/tryph0n/hybrid-tracker/blob/main/scripts/architecture.py)).
Read the Docs also builds each pull request, and the Docs job builds the same
pages with warnings as errors, so a broken page fails before the merge.

The data run builds a static front page and deploys it to GitHub Pages, at
https://tryph0n.github.io/hybrid-tracker/ after the first data run on `main`
([#73](https://github.com/tryph0n/hybrid-tracker/issues/73)).

## Alerts

These signals tell the owner that the data does not refresh. The section
[Alerts](maintainer.md#alerts) of the maintainer guide holds the detail and the
actions.

- A failed daily or manual run opens one issue with the label
  `pipeline-failure`. The next successful daily run closes it.
- A successful daily run pings a heartbeat monitor, which alerts the owner
  when no ping arrives. It catches a daily run that the external scheduler does
  not start, which fails nothing. The scheduler holds a GitHub token with the
  repository permission "Actions: write" on this repository only, because the
  dispatch call needs it and nothing more
  ([GitHub REST](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens)).
- The heartbeat waits for Data, Hugging Face publish and Source alerts only: a
  failed GitHub Pages job opens the failure issue and does not stop the ping.
- A source with a cause in the quality check gets its own issue, with the label
  `source-alert`.

## Trust boundaries and permissions

A job gets `contents: read` by default. A job that needs more sets its own
permissions, which replace the default. Each job below adds what its comment or
its work needs. The jobs with no block keep the default.

| Job | Permissions | Why |
| --- | --- | --- |
| Data | `contents: read`, `id-token: write` | The raw store signs in with the OIDC token of the run. |
| Stanford history | `contents: read`, `id-token: write` | The same, for the history run. |
| Hugging Face publish | `contents: read`, `id-token: write` | The publisher signs in with the OIDC token of the run. |
| Docker image | `contents: read`, `id-token: write`, `attestations: write`, `artifact-metadata: write` | The attestation of the build provenance is signed with the OIDC token of the run (step "Attest the build provenance"). |
| Lint | `contents: read` | The default: it only reads the repository. |
| Tests | `contents: read` | The default: it only reads the repository. |
| Checks | `contents: read` | It calls `ci.yml`, whose jobs only read the repository. |
| Docs | `contents: read` | The default: it only reads the repository. |
| Changelog | `contents: read` | The default: it only reads the repository. |
| Docker build check | `contents: read` | The default: it only reads the repository. |
| Deploy to Render | none | It has no checkout and calls no GitHub API: it calls the deploy hook with a secret. |
| Heartbeat | `contents: read` | The default: it pings the monitor with a secret and needs nothing more. |
| Report failure | `issues: write` | It opens or comments on the failure issue. |
| GitHub Pages | `contents: read`, `pages: write`, `id-token: write` | It deploys the site artifact to GitHub Pages, which checks the OIDC token of the run. |
| Source alerts | `contents: read`, `issues: write` | It opens, comments on or closes the source alert issues. |
| Close failure issue | `issues: write` | It closes the failure issue. |

A test compares this table with the workflow files, so a change of the
permissions of one job fails until the table follows.

Access to the stores is keyless. Each store has a Trusted Publisher with the
repository `tryph0n/hybrid-tracker`, the branch `main` and the workflow
`data.yml`, and it accepts a token only when these claims match exactly
([record 0003](decisions/0003-storage.md)). The steps of the Data job that use
the raw store run in each run of `data.yml`, with no branch condition. A pull
request run does not run them, because `ci.yml` has no such job. A manual run on another branch
runs them with a token whose `branch` claim is not `main`. A pull request from
a fork gets no repository secrets and a read-only token
([GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)).

The external scheduler that starts the daily run is outside this repository. It
holds a GitHub token with the repository permission "Actions: write" on this
repository only ([GitHub REST](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens)),
because the dispatch call needs it and nothing more.

The repository secrets are `DOCKERHUB_TOKEN`, `RENDER_DEPLOY_HOOK_URL`,
`EUVSDISINFO_API_URL`, `EUVSDISINFO_API_KEY` and `HEARTBEAT_URL`, and the repository variable is `DOCKER_IMAGE`; the section
[Settings](maintainer.md#settings) of the maintainer guide says what each one holds.
The datasets, the docs and the app are public and need no credential to read.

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

The hosts (Render, Docker Hub, GitHub Pages, the heartbeat monitor and Read the Docs) have no
record: the page states them as facts, and no record gives the reason of the
choice.
