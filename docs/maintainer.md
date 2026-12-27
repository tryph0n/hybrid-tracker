# Maintainer guide

Find the steps of a task, for the person who runs the project. For the data and
the dashboard, see the [home page](index.md).

- [Run the checks](checks.md): the commands to run before a push, the browser
  tests, a failed check, the upgrade of Mermaid or Streamlit, and the protection
  of `main`.
- [Add or change a source](add-a-source.md): the checklist of a new source, a fix of
  a mapping, a real drop of rows, a new version of Leiden or EuRepoC, newer town
  names and threat groups, the older days of Stanford, and the corrections by hand.
- [Change the app](app.md): a page, a filter, a text and its French, the data that the
  dashboard reads, and the files of the maps.
- [Run the data run by hand](#run-the-data-run-by-hand): after a merge, or for a
  missed day.
- [Change the schema](#change-the-schema): the data version and its tags.
- [Release](#release): the changelog, the tag and the notes.
- [Runbook](#runbook) and [Alerts](#alerts): the cause and the fix of a failed run,
  and the signals that tell you of it.
- [Rotate a credential](#rotate-a-credential) and [Roll back](#roll-back): a new
  value for a secret, and the return to an earlier image or dataset.
- [Settings](#settings) and [Security](#security): the secrets and variables of the
  repository, the set-up of the outside services, and the security rules.

## Set up

This sets up the project for development. To run only the app, see
[Run locally](index.md#run-locally).

Install [uv](https://docs.astral.sh/uv/), and Node.js 22.13 or later for the
Mermaid check of the docs. Then run:

```bash
uv sync --locked                 # the package, dev and pipeline groups, on Python 3.13
uv sync --locked --group docs    # the same, with the tools of the docs build
uv run pre-commit install        # Ruff and file checks before each commit
```

The Git hooks need uv on the `PATH`. To run them on every file, use
`uv run pre-commit run --all-files`. The tests need no environment variable.

## Contribution rules

These rules are for the pull requests of the maintainer. Outside pull requests are
not accepted.

- Open one pull request for each feature or set of related issues.
- Write its title as a
  [Conventional Commit](https://www.conventionalcommits.org/en/v1.0.0/),
  `type(scope): description`, because it becomes the title of the squash commit.
- Write code, commits, issues and docs in English. The only French text is
  [the translation of the app](app.md#change-a-text).
- Give the reason for each new dependency in the pull request.

## Record a decision

A new service, a new storage layer, a new framework or a major version of the schema
needs a decision record. The [decision log](decisions/index.md) says how to add one.

## Change the schema

A new or renamed column changes every stored file. Update every adapter, run
`uv run tracker rebuild` (a raw store needed, no download: it replays the
stored payloads, so the diff shows only the schema change; add `--allow-shrink`
if the change drops rows on purpose), and update `tests/fixtures/events/` and the `HEADER` in
`tests/test_ingest.py`. `docs/conf.py` reads
`schema.py` without importing it: keep `COLUMNS`, `CLUSTER_COLUMNS`, `REQUIRED`
and the lists of `ALLOWED_VALUES` as literal lists, and one comment on each
column line. It reads in the same way `SOURCE_COLUMNS` of `schema.py` and
`COLUMNS` of `pipeline/quality.py`, with the comment on the line of each name, and
`EUROPEAN_STATES` of `schema.py`, a `frozenset` of literals. It also reads
`SCOPE_START` of `schema.py`, `LAT_RANGE`, `LON_RANGE` and `RECHECK_DAYS` of
`sources/stanford.py` and `HEAD_DAYS` and `FULL_INTERVAL` of
`sources/euvsdisinfo.py` for the data dictionary: keep them as a literal, a tuple
of literals, `timedelta(days=N)` and `date(Y, M, D)`.
`CLUSTER_COLUMNS` are for the published tables only: the build adds
them (`tracker.pipeline.dedup`), and `validate` on a clean table does not ask for them.

A renamed column also changes `src/streamlit_app.py` and
`src/tracker/display/labels.py`, and for `event_status`
or `attribution`, the section
[Reading the data](data-dictionary.md#reading-the-data) of the data dictionary.

Raise `SCHEMA_VERSION` in `src/tracker/schema.py`. The data version changes
by this rule (record 0007):

- Major: a column, table, file or value is removed or renamed.
- Minor: any other change of form, a new source included.
- Patch: a fix of values that the processing of the project produced wrongly,
  with the same columns, tables, types and allowed values.
- A daily refresh changes no version.

Write the trailer `Data-Version: <version> <change in the imperative mood>` in
the last paragraph of the squash commit message, with the other footers
(`Closes #n`). For example: `Data-Version: 2.7.0 add the table gnss_interference
(NonCommercial dataset only)`. It gives the data entry of the changelog and
replaces the usual entry of that commit. With two or more commits, the default
squash message lists the commits: move the trailer to the last paragraph before
the merge. The `Changelog` check reports a missing trailer.

Add an entry with the mapping from the old version to the
`Versions` section of `cards/versions-open.md`, and of `cards/versions-nc.md`
for the new dataset. The publish job tags each dataset `v<SCHEMA_VERSION>` on
the last commit of the first publish with that version that finishes. Check the tags after the
first run on `main`. The run token may not be allowed to create a tag. Then the
job warns and goes on, and the run summary gives the tag and the commit. Create
the tag by hand with your own login (the tag is never moved or recreated):

```bash
hf repos tag create sam-bot/europe-hybrid-incidents v<SCHEMA_VERSION> --repo-type dataset --revision <last commit of the publish>
hf repos tag create sam-bot/europe-hybrid-incidents-nc v<SCHEMA_VERSION> --repo-type dataset --revision <last commit of the publish>
```

## Pipeline

Four workflows in `.github/workflows/` run the system. The section
[Runs](high-level-design.md#runs) of the high-level design lists the jobs, how
they connect and when each one runs.

| File | Runs on | Does |
|---|---|---|
| `ci.yml` | each pull request, each push to `main`, and a call from `deploy.yml` | The checks. It needs no secret. |
| `data.yml` | a dispatch call of the external scheduler each day at 04:17 UTC (input `scheduled` true), and by hand | Refresh, build, publish, quality, the static front page (a call of `pages.yml` after the publish), alerts and heartbeat. One run at a time (concurrency group `data`). |
| `deploy.yml` | a push to `main` that changes a file of the image | Checks, then image, deploy and a health check, and the static front page (a call of `pages.yml` after the checks, next to the image). |
| `pages.yml` | a call from `deploy.yml` or `data.yml`, and by hand | The static front page on GitHub Pages. One deploy at a time (concurrency group `pages`, queued, never cancelled). |

The jobs of `ci.yml` have fixed names, and a branch rule can require them by
name: `Lint`, `Tests`, `Docs`, `Changelog` and `Docker build check`. Do not add
a `paths` filter or a matrix to them: a required check that never reports
blocks the pull request. A job that an `if:` skips counts as passing, but
keep `if:` out of these jobs, so a required check always runs.

- On the daily or a manual run, Data refreshes the live sources and builds the
  published tables. The bot writes nothing to `main`: the data goes to the raw
  store and, with the publish job, to the two datasets. The tests do not run
  there: Tests runs in `ci.yml`.
- The Pages job is in `pages.yml`. `deploy.yml` calls it after the checks of each merge that changes an
  image file, `data.yml` calls it after Publish (and only when Publish succeeded), and it can run by hand.
  It runs on `main` only and checks out the head of `main`. It reads no artifact: `tracker site` reads the
  published dataset on the Hub at the revision of the dashboard (`HYBRID_TRACKER_REVISION` is set on Render only, so the page
  reads `main`). The job installs without Streamlit, compiles the catalogues (`pybabel compile`), builds the site with
  `tracker site`, which fails when a language has no compiled catalogue, deploys it through the
  `github-pages` environment (branch policy `main`), then requests `/en/` and `/fr/` and fails
  unless both answer 200. The site is at https://tryph0n.github.io/hybrid-tracker/. A change to
  `pages.yml` alone goes live at the next run that calls it or a manual run, because it is not a file of the image.
- A data run changes no file of the repository, so it starts no `deploy.yml` run. A new
  snapshot of the published events reaches the image with the next change of an
  image file. This is acceptable, because the app reads the Hub first.
- `deploy.yml` starts on a push to `main` that changes `Dockerfile`,
  `.dockerignore`, `README.md`, `pyproject.toml`, `uv.lock`, `.streamlit`,
  `src` or the file itself. Its first job, Checks, calls `ci.yml`, and the image job needs it: a
  commit whose checks fail is never published. These checks also run in the
  push run of `ci.yml`, so a push that changes an image file runs them twice.
- The image tag is a hash of the `Dockerfile` and of every file the build
  reads: `.dockerignore`, `README.md`, `pyproject.toml`, `uv.lock`,
  `.streamlit` and `src`.
  The packages come from `uv.lock`, so a lockfile change gives a new
  tag. A change to any of them gives a new tag.
  The tag also hashes the revision of the snapshot of the published events (see
  [Dashboard data](app.md#dashboard-data)), so a new publish gives a new tag.
  `.dockerignore` is one of them, because it decides which files a `COPY`
  line puts in the image. A new `COPY` line or a new bind mount in the
  `Dockerfile` must also go in the `git ls-tree` line of the Docker image
  job and in the `paths` of `deploy.yml` (`tests/test_image.py` checks both). The same inputs give
  the same tag, and nothing is pushed to Docker Hub. `latest` moves only when a
  new tag is built. After a revert to an earlier tag, `latest` stays on the
  newer image.
- The publish job takes the published tables of the Data job (`tracker build`
  and `tracker quality`) and runs
  `tracker publish` once per dataset: `open` to `sam-bot/europe-hybrid-incidents`
  and `nc` to `sam-bot/europe-hybrid-incidents-nc`. It runs on `main` only. A publish makes one
  commit per dataset when it has at most 99 operations (files added and files
  deleted), which a daily run does. A larger publish, for example a rewrite of
  every month file of a table, makes several commits: the month files fill
  the first commits, and the last commit holds the month files that are left,
  the tables, a card generated from the source registry and from
  `cards/versions-<family>.md`, and (for `open`) the deletion of `eodi.csv` and
  `leiden.csv`. The job downloads each commit after it
  is made and compares each file it sent byte for byte. A missing or different
  file, or a failed commit, stops the job: no later commit and no tag. If a
  commit before the last one stops the job, `main` holds new month files next to
  the tables and the card of the previous publish until the next run, which
  sends the month files that still differ. If the read-back of the last commit
  fails, `main` holds that commit with no tag. A push to `main`
  does not publish: the next daily or manual run does. The job creates the
  tag `v<SCHEMA_VERSION>` on the last commit of the publish when it does not exist, and never moves or deletes a
  tag. If the Hub refuses the tag, the job warns, goes on, and the run summary
  gives the tag and the commit: see [Change the schema](#change-the-schema).
- Render redeploys the tag of the run on every `deploy.yml` run, also when the
  tag did not change. The job then polls
  `/app/static/version.txt` on the public address for 10 minutes at most, until
  it shows that tag, and a last step checks that `/_stcore/health` answers 200.
  The image writes the file from the build argument
  `IMAGE_TAG`. The poll also wakes a sleeping free service, and the job is
  skipped with the deploy when the secret is not set.
- The Docker build check builds the image
  without pushing it, and checks the user and the health check of the image. It
  then starts two containers at once: the first, and a second with no network.
  It installs Chromium while they warm up, then runs the waits. Each wait counts
  its limit from the start of its own container, not from the start of its poll:
  60 s for `/_stcore/health` to answer 200, 120 s for the Docker health status
  `healthy`, 60 s for the first warm-up line, and 90 s for the line
  `start: Warm-up done` of the second container (it reads the snapshot of the
  image, so a failed warm-up fails the check). A wait that times out prints the
  log of its container and fails. The browser tests start only after every one
  of these checks, and no step starts or stops a container after that. The first container
  must also log the line `start: Arrow memory pool: system`. The check then runs `browser_tests` against the first container on 2 workers (`-n 2 --dist loadgroup`; the page
  list, in both languages, both themes and both widths, plus the address bar,
  the language switch and the swipe over the charts, with an
  [accessibility scan](checks.md#correct-a-contrast-fault) and a check of
  [cut and covered texts](checks.md#correct-a-cut-or-covered-text) on each page; the check of the checks,
  `test_checks.py`, serves its small apps from the checkout on the runner), and uploads the
  screenshots as the artifact `browser-screenshots`, also when a test fails.
  The browser step times out at 12 minutes and the job at 20, so a slow run still uploads the screenshots. It needs no secret, and it is a required check (see [Protect main](checks.md#protect-main)).
- On a new tag, the Docker image job builds the image, scans it with Trivy and
  writes the full report in the job summary. A critical finding that has a fix
  fails the job before the push. An unfixed finding does not. The job then
  starts the scanned image with no network and waits for the line
  `start: Warm-up done` (90 s) and the Docker health status `healthy` (120 s),
  each counted from the start of the container, as the Docker build check does.
  A failed start check prints the container log and stops the job before the
  push. The job logs in to Docker Hub only after the scan and the start check,
  so the token is not on the runner while they run. It then pushes the tag,
  compares the layer list of the pushed image with the one of the scanned image
  after the push and before the attestation, attests the build provenance, and
  moves `latest` to the tag. A failed comparison (a different list, an empty
  list or a failed read) leaves the tag on Docker Hub with no attestation and
  `latest` unmoved, so the Deploy job does not run and a rerun builds the tag
  again. To check the attestation of a tag, run
  `gh attestation verify oci://index.docker.io/<DOCKER_IMAGE>:<tag> --repo tryph0n/hybrid-tracker`.
  A tag that is already published and attested is not built again. A
  published tag without a valid attestation, such as a tag from before the
  attestation existed or after a failed attestation step, is built, scanned,
  pushed and attested again from the new run. After a failed attestation step,
  re-run the failed `deploy.yml` run in Actions (`deploy.yml` has no
  `workflow_dispatch`): `latest` has not moved.
- The jobs of `deploy.yml` run on a push to `main` only. The image and Deploy
  jobs do nothing until their variable or secret is set. A failed `deploy.yml`
  run opens no issue: read it in Actions.

### Run the data run by hand

Run `gh workflow run data.yml`, or use Actions, data, Run workflow. A run
with no input never runs Close failure issue or Heartbeat. To start a missed
daily run, run `gh workflow run data.yml -f scheduled=true`: it runs both jobs,
like the daily run. On a branch other than `main`, run `gh workflow run data.yml --ref <branch>`.
Such a run writes nothing to the raw store and publishes nothing: the store
accepts only a run of `data.yml` on `main`
([record 0003](decisions/0003-storage.md)), and the publish job runs only on
`main`. The section [Runs](high-level-design.md#runs) of the high-level design
gives the jobs that run on a branch.

## Settings

In the GitHub repository settings, Secrets and variables, Actions:

| Name | Kind | Value |
|---|---|---|
| `DOCKER_IMAGE` | variable | Public Docker Hub repository, `<user>/<repository>`. The namespace must be the Docker Hub login: the job logs in with it. |
| `DOCKERHUB_TOKEN` | secret | Docker Hub access token with Repo Read & Write scope |
| `RENDER_DEPLOY_HOOK_URL` | secret | Deploy hook of the Render service (Settings, Deploy Hook). The service image must be the repository in `DOCKER_IMAGE`: Render rejects an image from another repository. |
| `EUVSDISINFO_API_URL` | secret | Address of the EUvsDisinfo server, from the provider. It starts with `https://`. Only the step "Refresh live sources" of `data.yml` reads it. Never write the value in the repository, a log or an issue. |
| `EUVSDISINFO_API_KEY` | secret | Access key of the EUvsDisinfo server, from the provider. It goes in a request header. Only the step "Refresh live sources" of `data.yml` reads it. Never write the value in the repository, a log or an issue. |
| `HEARTBEAT_URL` | secret | Ping address of the heartbeat monitor (see "Alerts"). Until it is set, the Heartbeat job is green and sends nothing. |

The Render service is a web service created from the image
`docker.io/<user>/<repository>:latest`. It runs on the free plan, with
`PORT=8501` and the health check path `/_stcore/health`. It sleeps after 15
minutes without visits. Set `DOCKER_IMAGE` and `DOCKERHUB_TOKEN`, and let one
`deploy.yml` run push the image, before you create the service. Then set
`RENDER_DEPLOY_HOOK_URL`.

The free plan has 0.1 CPU and 512 MB. Most of the memory above the data is memory
that the allocators keep after the app frees it, so the runtime stage of the
`Dockerfile` sets two environment variables (not the settings of the Render
service, so that the container of CI and a local measure run with the same
settings):

- `ARROW_DEFAULT_MEMORY_POOL=system`: Arrow takes its memory from the malloc of
  the C library, not from its own pool (mimalloc).
- `MALLOC_ARENA_MAX=2`: glibc makes at most 2 arenas, not a number that follows
  the visible CPUs. The glibc arenas then do not depend on the CPUs of the host.

At start, the app logs `start: Arrow memory pool: system`. For a value that it
does not support, Arrow logs a warning and keeps its default pool, so the image
would lose the saving with no failure. The step "Check that the container logs
the Arrow memory pool as system" of the Docker build check fails when the line
is missing or names another backend. No check reads the arena cap of glibc: it
logs no line.

The publish job needs no secret. Create the two public datasets on Hugging Face
first. In the settings of each one, add a Trusted Publisher with repository `tryph0n/hybrid-tracker`,
branch `main` and workflow `data.yml`. Renaming the repository, the branch
or the workflow file breaks the trust: delete the Trusted Publisher and add it
again with the new values. A Trusted Publisher token writes to one dataset only,
so the job has one step per dataset, each with its own `HF_OIDC_RESOURCE`.

The docs are built on Read the Docs (project `hybrid-tracker`) from the `docs/`
folder, with `.readthedocs.yaml`. It sets `fail_on_warning`, so a warning fails
that build too. The project has pull request previews on.

## Runbook

A failed run shows a red job in Actions. Read the log of that job first. For a
check of a pull request (`ci.yml`), see
[Fix a failed check](checks.md#fix-a-failed-check). The jobs of the daily run come
from `data.yml`, the image and Deploy jobs from `deploy.yml`, and the GitHub Pages
job from `pages.yml` (it shows in the run that called it).

| Failed job | Likely cause | Action |
|---|---|---|
| Data, refresh | The upstream format changed, an unknown label, the shrink guard, an outage | The source keeps its last clean table and the other sources go on: the run stays green and the run summary names the source with its error. Run `uv run tracker ingest <name>` locally and read the error. Fix the adapter, or wait for the upstream, then run the data run by hand. For a real correction, see [Accept a real drop of rows](add-a-source.md#accept-a-real-drop-of-rows). |
| Data, a source alert | A cause of one source in the quality check: a refresh that failed after a successful download (for a static source, any failed refresh), no clean table, no row, no successful fetch for more than three days, or, for a context source, no new day stored for more than 7 days (Stanford) or 14 days (EUvsDisinfo). The run stays green. | Open the issue `Source alert: <source>` (label `source-alert`): it lists the causes of the last run. Fix each cause as in the row "Data, refresh". A failed download of a live source of less than three days is no cause: the issue lists it apart, under the heading `Failed download (not a cause by itself, it keeps no issue open):`, and this failure alone neither opens nor keeps the issue open. A cause that comes from an earlier run, when a later download failed, has the time of that run. The issue closes by itself on the first run where the source has no cause. |
| Data, build | An adapter bug, or a published table that breaks the schema. The error usually names the column. | Find the cause, fix it, push. |
| Docker image | A broken `Dockerfile` that the check missed, an expired token, a wrong namespace, a Docker Hub outage, an image that does not start with no network, a pushed image whose layers differ from the scanned image | For a build error, run `docker build .` locally and fix it. Else check `DOCKERHUB_TOKEN` and `DOCKER_IMAGE`, then re-run the failed `deploy.yml` run. For a failed start check, read the container log in the step. For a failed layer comparison, re-run the failed `deploy.yml` run: it builds, scans and pushes the tag again. |
| Deploy to Render | Render rejected the hook call: 404, the hook URL is old or wrong; 400, the image is not in the repository of the Render service; 409, the service is suspended or the workspace cannot deploy. Or the step "Wait for the new image to answer" failed: the app did not serve the tag of the run at `/app/static/version.txt` within 10 minutes, because the new image does not start or Render keeps the old one | 404: copy the hook from Render (Settings, Deploy Hook) and set the secret again. 400: make `DOCKER_IMAGE` the repository of the Render service. 409: resume the service. Wait failure: read the deploy logs in Render, check `PORT` and the health check path, and open the app address to see which tag it serves. Then re-run the failed `deploy.yml` run. |
| Hugging Face publish | `invalid_grant`: the Trusted Publisher claims do not match, or one of the two datasets has no Trusted Publisher; or a Hugging Face outage | Check the Trusted Publisher settings, then run the job again. The upload is idempotent. |
| Hugging Face publish | "Read-back failed": the downloaded dataset commit does not hold the same bytes as the build folder, or still holds a deleted file: a file that the upload skipped, or that differs on the Hub | Run the job again, then compare the files on the Hub. |
| Hugging Face publish | A warning "Could not create the tag": the run token cannot create tags | Create the tag by hand, see [Change the schema](#change-the-schema). |
| GitHub Pages, build (`pages.yml`) | The step "Build the site" is red, for example a `UserError` when the Hub cannot be read or no event passes the default filters | The cause is in the log of the step. Run `uv run tracker site` to see it: it reads the dataset on the Hub. |
| GitHub Pages, deploy (`pages.yml`) | The step "Deploy to GitHub Pages" is red: Pages is not set to the source GitHub Actions, or the `github-pages` environment refuses the branch | Check Settings, Pages (source GitHub Actions) and Settings, Environments, `github-pages` (branch `main`), then run the job again. |
| GitHub Pages, check (`pages.yml`) | The step "Check that both pages answer" shows a code other than 200 for `/en/` or `/fr/` after five tries: the site has no such folder, or Pages serves it late | Read the log of the step and open the page, then run the job again. The step requests only the two pages with `curl`, so it wakes nothing. |
| Read the Docs | A warning or error in the docs build on Read the Docs. On a pull request it shows as a failed check; for `latest`, see Builds in the Read the Docs project. | `latest` stays on the previous version. Fix the docs and push. |

A green Deploy job means that Render accepted the deploy and that the app
serves the tag of the run. When the secret is not set, the job is green and
checks nothing.

The download of the Stanford days trusts the system roots. On 2026-12-07 the
server sent its full chain, and its certificate is valid to 16 June 2027. A TLS
error can mean that the server no longer sends the intermediate certificate;
`openssl s_client -connect waas-nas.stanford.edu:443 -servername waas-nas.stanford.edu -showcerts` shows the chain.

A local run of EUvsDisinfo needs the two variables `EUVSDISINFO_API_URL` and
`EUVSDISINFO_API_KEY`. The [Settings](#settings) table lists them. Never write the
value of one of them, or a host, in the repository, a log or an issue. The run does a
head read of the newest cases or a full read of every case: see `fetch_pages` in
[the module](autoapi/tracker/sources/euvsdisinfo/index.rst). Each failure has an
effect and an action:

- A variable is not set, is empty, or is malformed (a character that is not
  printable ASCII; an address that does not start with `https://`, has no host
  or cannot be parsed). The source fails before any request. The error names
  the variable, never its value. The check runs inside the call, so the error
  has the download mark, and the alert counts it only after three days, as a
  failed download (row "Data, a source alert"). Action: set the variable or the
  secret.
- A call fails in the head read (at any page), or at the first page of a full
  read. Nothing is saved. It is a failed download, so the alert counts it only
  after three days. Action: read the error text of the call in the run summary.
  It names the step of the call (`connect`, `request` or `read`) and the cause:
  a failed step (the type of the error), an HTTP status with the error of the
  server when it gives one, an answer with HTTP 200 that holds an error or no
  response to the request, no answer within 20 seconds, or an answer that has
  not the recorded form.
- The head read reaches its 30 pages before the cut-off. This can happen only
  when cases were stored before the run. Its pages are saved, the source
  fails, and cases can be missing until the next complete full read. The error
  has no download mark, so the alert lists it at once. Action: none, unless
  the next full read is also incomplete, because a complete full read reads
  every page down to 1 January 2022.
- A full read is incomplete: it reaches its page cap or its time budget, or a
  call fails after the first page. Its pages are saved and no case leaves the
  table. The source fails with a text that names the cause, and the next run
  tries a full read again. The error has no download mark, so the alert lists
  it at once. When the page cap or the time budget repeats, the list has more
  than 100 pages from 1 January 2022, or the pages take more than about 4.8
  seconds on average (8 minutes for 100 pages). Action: change the cap
  or the budget in the code, and keep the data job under its 30-minute limit
  ([data.yml L62](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/data.yml#L62)),
  because the other sources run in the same job.
- The mapping refuses a case (for example a case with no id, date or url, an
  unknown country, a date that is not an integer number of Unix seconds or is
  outside 1 January 2000 to the day of the run, or an address that is not
  `https` on the host of the cases), or a stored page has not the form of the
  recorded answer. When the write of the month files refuses a case or a page,
  the pages of the run stay saved. A date that a read refuses stops the read
  before the save of its page: the head read then saves nothing, and the full
  read keeps only its earlier saves of 50 pages. The error has no download
  mark, so the alert lists it at once, as a refresh that failed after a
  download. Action: as in the row "Data, refresh" of the runbook.

## Alerts

Three signals tell the owner that the data does not refresh.

- A failed daily or manual run opens one issue with the label
  `pipeline-failure` and the link of the run. While that issue is open, each
  new failure adds a comment to it. The next successful daily run closes
  it. A green manual run without the input `scheduled` does not. A pull request or a push never opens or
  closes it.
- A job that GitHub stops at its time limit counts as a failure for this issue:
  it opens the issue or adds a comment, and that run does not close the issue
  or ping the heartbeat monitor. A cancel by hand in a run with no failed job
  opens no issue, closes none and sends no ping.
- The heartbeat waits for Data, Hugging Face publish and Source alerts only: a failed GitHub Pages job
  (a call of `pages.yml`) opens the failure issue and does not stop the ping.
- A successful daily run pings a heartbeat monitor (an OpenStatus heartbeat
  with a period of 1 day and a grace of 1 day), with the address in
  `HEARTBEAT_URL`. A manual run without the input `scheduled` does not ping. The monitor alerts the owner
  when no ping arrives for 48 hours. A daily run that the external scheduler does not start fails
  nothing and opens no issue: only this alert shows it.
- A source with a cause in the quality check has its own issue, titled `Source alert: <source>`, with the label `source-alert`. The Source alerts job of a daily or manual run opens it, or comments on it when it is already open, with the causes of that run. The comment lists the causes first, each one keeps the issue open. When a live source has a failed download in the run, a second part follows with the heading `Failed download (not a cause by itself, it keeps no issue open):` and the error: a failed download of less than three days opens no issue and keeps none open, and after more than three days it is also the cause "no successful fetch ... (more than 3 days)". A cause that a later failed download left in place (a refresh that failed after a download) names the run where it failed. The closing comment `No cause remains for this source in the run <url>.` carries the second part too when the download still fails. The job closes the issue only on the first run where the source has no cause: a source with two causes stays open until both end. When a source has two or more open alert issues (for example one opened by hand with the same title and label), the job keeps the one with the lowest number, because it holds the history. In the same run it closes each other one with a comment that names the kept issue (`#<number>`) and says that the alert goes on there, with or without a cause. A successful fetch ends only the cause "no successful fetch for more than three days", not "no new day stored" of a context source (7 days for Stanford, 14 days for EUvsDisinfo), which ends when a run stores a new day. The job needs the Data job to succeed, and the Close failure job does not touch this label. The heartbeat pings after a run with no failed Data, Hugging Face publish or Source alerts job, even when a source has a cause: it shows that a run succeeded, not that each source is fresh.

On a failure issue, open the linked run and follow the table above. On a
heartbeat alert, check the run list of `data.yml` in Actions, the invocation log
of the external scheduler and the expiry of its token. If the last daily run is
green, check that `HEARTBEAT_URL` is the address of the monitor. A manual run
with `scheduled` true (`gh workflow run data.yml -f scheduled=true`) starts a
missed daily run.

The external scheduler lives outside this repository. It sends the dispatch
call of `data.yml` with `scheduled` true at 04:17 UTC. Its GitHub token has the
repository permission "Actions: write" on this repository only. Create a new
token before the old one expires, and put it in the scheduler, not in the
repository settings.

## Rotate a credential

- Docker Hub token: create a new token with Repo Read & Write scope, run
  `gh secret set DOCKERHUB_TOKEN` (it prompts for the value), then delete the
  old token.
- Heartbeat address: in the monitor, create a new heartbeat or rotate its
  address, then run `gh secret set HEARTBEAT_URL`.
- Render hook: in Render, Settings, Deploy Hook, click Regenerate Hook. The old
  URL stops working at once. Copy the new URL and run
  `gh secret set RENDER_DEPLOY_HOOK_URL`.
- EUvsDisinfo address: ask EUvsDisinfo for the new address, then run
  `gh secret set EUVSDISINFO_API_URL` (it prompts for the value).
- EUvsDisinfo key: ask EUvsDisinfo for a new key, then run
  `gh secret set EUVSDISINFO_API_KEY` (it prompts for the value).

## Roll back

- App: deploy an earlier image. Copy the hook URL from Render (Settings,
  Deploy Hook), take an earlier tag from Docker Hub, and run:
  `curl -fsS --get --data-urlencode "imgURL=docker.io/<user>/<repository>:<tag>" "<deploy hook URL>"`.
  Take the tag from Docker Hub: it also depends on the snapshot revision, which
  the git history does not hold. The "Name the image" step of the Docker image
  job prints it ("snapshot revision ...").
  This lasts until the next push to `main` that changes an image file and reaches the Deploy job. To keep the earlier version, `git revert` the bad change on `main` in a pull request.
- Data: set `HYBRID_TRACKER_REVISION` on the Render service to an earlier
  dataset revision (see [Dashboard data](app.md#dashboard-data)). The app then
  reads that revision. For a live source, the next publish moves `main` of the
  dataset again, so unset the variable to follow `main`.

## Release

The version is written by hand in `pyproject.toml` only. The package reads it
from its metadata (`tracker.__version__`).

A release comes at the end of each milestone, when its last issue closes. It
covers each change merged since the last release, from any milestone. Until
1.0.0, each release raises the minor version (0.2.0, 0.3.0). The code version
and the data version are two separate lines: a data version does not set the
code version (records 0003 and 0007).

`CHANGELOG.md` follows [Common Changelog](https://common-changelog.org/). The
file changes only in a release pull request.

- The file has the heading `# Changelog` and then only releases, newest first.
  It has no `[Unreleased]` section. A release heading is `## [X.Y.Z] - YYYY-MM-DD`,
  and the version links to its GitHub release.
- The categories come in this order: Changed, Added, Removed, Fixed. In a
  category, the breaking changes come first, then the data entries, then the
  other changes, newest first. A breaking change has the prefix `**Breaking:** `.
- An entry is the description of the commit in the imperative mood, and ends
  with one link to its commit. It has no type, scope, pull request number or
  author name.
- A data entry has the prefix `**[Data X.Y.Z](<card section>):**`, from the
  trailer `Data-Version` of the commit. A major data version also has the
  prefix `**Breaking:** `.
- A commit that breaks a reader and whose type is hidden in the changelog
  (`docs`, `ci`, `test`, `style`, `chore`) is marked breaking (`!`), so that the
  draft holds it.
- The sections of the file are the notes of the GitHub release. They hold only
  a notice and change groups. Facts that are not changes go after the section,
  in the notes of the release only.

Steps:

1. In one pull request, set `version` in `pyproject.toml` and run `uv lock`.
2. Write the draft of the new release and add it at the top of `CHANGELOG.md`:
   `uv run git-cliff --unreleased --tag vX.Y.Z --prepend CHANGELOG.md`. The
   draft reads the merged commits, and needs the full history and the tags.
   For the first release under these rules only: also remove the `[Unreleased]`
   section, its link line at the end of the file, and the four lines of text
   between the `# Changelog` heading and the first section. Take from the
   `[Unreleased]` text the facts that a commit title lacks.
3. Edit the draft by hand: remove noise (a `build` commit that changes only
   development dependencies), rephrase an unclear entry, merge related changes,
   skip changes that cancel each other, move an entry whose category is wrong
   (a `feat` that changes an existing behaviour), and add the entries of the
   changes with a hidden type that users see (a `docs` commit for a new
   documentation). Keep one commit link at the end of each entry.
4. Commit the change of `version`, `uv.lock` and `CHANGELOG.md`, with the commit
   that sets the new version as the last commit. Then run
   `uv run python scripts/check_changelog.py`. The check reads the committed
   history, so it sees the new version only after this commit. In this pull
   request it fails until each data version up to this commit has its data
   entry in the file.
5. Squash-merge it with a Conventional Commits title, then pull `main`.
6. Tag the squash commit: `git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`.
7. Publish the release with the section as its notes: copy the section of
   `CHANGELOG.md` to a file, then run `gh release create vX.Y.Z --verify-tag --notes-file <file>`.
8. Check that the release page shows the notes.

To see the changes not yet released, run `uv run git-cliff --unreleased`.

A trailer forgotten on `main` is fixed by a pull request that adds a
`commit_preprocessors` line for that commit in `cliff.toml`, because the
history of `main` is never rewritten.

## Security

Every action in `.github/workflows` is pinned to a full commit SHA, with the
full version in a comment on the same line, for example
`actions/checkout@<sha> # v7.0.1`. A tag can be moved to other code, a SHA
cannot. Dependabot updates both the SHA and the comment. To add an action, take
the commit SHA of the tag (for an annotated tag, the commit it points to) and
write the version as `# vX.Y.Z`.

The build backend is pinned too. `[tool.uv] build-constraint-dependencies` in
`pyproject.toml` fixes `uv_build` to one exact version with the `sha256` of
each wheel of that release (no hash of the sdist, which builds with an unpinned
`maturin`), and `uv.lock` records them. A uv whose own backend is not that
version downloads the pinned wheel and stops on a hash mismatch. The pin is the
version of the uv stage of the `Dockerfile`, so the image build keeps the
bundled backend and downloads nothing. To move the pin, for example after a
Dependabot pull request on that uv stage:

1. Set the new version in `build-constraint-dependencies`, with the `sha256` of
   each wheel from `https://pypi.org/pypi/uv-build/<version>/json`.
2. Keep the version inside the range of `[build-system] requires`. Move the
   range first when it does not hold the new version, or every build stops.
3. Run `uv lock`, and commit `pyproject.toml` and `uv.lock` with the
   `Dockerfile`.

Two rules keep the job token away from third-party code:

- Each `actions/checkout` step sets `persist-credentials: false`, so the token
  is not left on the runner for the later steps (npm install scripts, Python
  packages, actions). A checkout that keeps the token says in a comment which
  later step of its job needs it, for example a `git push`.
- A job gives `GH_TOKEN` only to the steps that run `gh`. An `env` at job level
  is allowed only when the job has one step.

These repository settings are on: code scanning default setup (languages
`python` and `actions`), secret scanning with push protection, and private
vulnerability reporting, the dependency graph, Dependabot alerts, Dependabot
security updates and grouped security updates. Grouped security updates put the
security updates of each ecosystem, across directories, in one pull request, so
one CI run replaces several. They need the dependency graph, Dependabot alerts
and Dependabot security updates to be on first. Code scanning uses the default setup, so do not add a
CodeQL workflow: the two are mutually exclusive. The policy is in
[`SECURITY.md`](https://github.com/tryph0n/hybrid-tracker/blob/main/SECURITY.md)
at the repository root. Keep it outside `docs/`, because Sphinx warns about a
document that is in no `toctree`, and the docs build fails on a warning.
