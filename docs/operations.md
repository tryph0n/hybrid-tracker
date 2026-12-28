# Operations

Find what to do when something fails, and how to roll back or rotate a credential.

## When something fails

| You see | First action | Fix |
| --- | --- | --- |
| An issue `Pipeline run failed` | Open the last run that the issue links, and find the job that failed or was cancelled. | [Data run](#data-run) |
| An issue `Source alert: <source>` | Read the causes in the last comment, or in the issue when it has none. The run stays green. | [Source alert](#source-alert) |
| A mail of the heartbeat monitor | No daily run sent its ping. Open the list of runs of `data.yml` in Actions. | [Missing heartbeat](#missing-heartbeat) |
| A red run of `deploy.yml` | Find the job that failed. If it is Checks or Docker image, the app keeps its earlier image. | [Deploy](#deploy) |
| A red job GitHub Pages | Find its red step. | [GitHub Pages](#github-pages) |
| An app that does not open or has a fault | Wait one minute: the app sleeps after 15 minutes with no visit. | [App](#app) |
| A red build of Read the Docs | Open its log. The docs online stay on their earlier version. | [Read the Docs](#read-the-docs) |
| A run summary that asks for a tag | Take the version and the commit from the summary. The publish itself succeeded. | [Create the tag by hand](versions.md#create-a-tag-by-hand) |
| A red check on a pull request | Open the log of the check. | [Fix a failed check](checks.md#fix-a-failed-check), or [merge past a broken one](checks.md#merge-a-fix-when-a-required-check-is-broken) |

## Runbook

Open the log of the job that failed or was cancelled, and look for its message below. If the
cause is outside the code, use "Re-run failed jobs" in Actions. If it is in the code, merge
the fix and [start a new run](#run-the-data-run-by-hand): a re-run uses the old commit.

### Data run

The failures of `data.yml`:

| Job and message | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| Any job except Stanford history: no answer, HTTP 5xx, or a stop at the time limit | An outage or a slow service. | The next daily run does the work again. If the failure comes back, find the slow or failing step in the log. | Nobody, the first time |
| Data: `refused with HTTP 409` or `412` | Another write to the raw store during the run. | Re-run the failed jobs, or wait for the next daily run. | Nobody |
| Data: `refused with HTTP 403` | The private storage of the account is full, or the raw store does not accept the job. | If the settings of the account show a full storage, take a larger plan: a deletion frees nothing, because the raw store [only grows](decisions/0003-storage.md#consequences). Else check the Trusted Publisher, as in the next row. | Maintainer |
| Data or Hugging Face publish: `invalid_grant` | The Trusted Publisher of the dataset (for Data, the raw store) is missing, or names another repository, branch or workflow. | Correct it in the settings of the dataset ([values](#first-setup)), then re-run the failed jobs. | Maintainer |
| Data: red step "Build the published tables" | A fault in an adapter, or a line of `curation/` that names a missing event. | [Sign in](add-a-source.md#how-a-source-runs), then run `TRACKER_STORE=hf uv run tracker build` to see the error on the same data. Correct the code or [the line](add-a-source.md#correct-the-data-by-hand). | Maintainer |
| Hugging Face publish: `Read-back failed`, or a refused commit | The Hub did not keep a file of the upload, or had an outage. | The next run sends only what differs. If the failure comes back, compare the files on the Hub with the artifact `published-tables` of the run. | Nobody, the first time |
| Stanford history: any error, or a stop at the time limit | The server of Stanford is slow or down. | [Start the job again](add-a-source.md#fetch-the-older-days-of-stanford). The next daily run closes the issue, but does not start this job. | Maintainer |
| Documented examples: `Example <n> of load-the-data.md` and `fails` | A package, the Hub or the data changed. The publish went on. | Run `uv run python scripts/check_examples.py`, then correct the page or the data. | Maintainer |
| Documented examples: only the warning `the service gives no answer` | An outage or the end of the [dataset viewer](https://huggingface.co/docs/dataset-viewer/index). | If it comes back each day, check that the service still exists. If not, remove the section [HTTP requests](load-the-data.md#http-requests). | Nobody, the first time |

After a publish that stops halfway, `main` of the dataset can hold new month files next to
the old tables, or the new tables with no tag, until the next run.

### Source alert

For Stanford or EUvsDisinfo, look first in [the second table](#stanford-and-euvsdisinfo):

| Text in the issue | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| `refresh failed`, with two totals: `380 events, 431 before` | An outage of the source, or a real correction. | [Check the drop](add-a-source.md#accept-a-real-drop-of-rows) before you accept it. | Maintainer |
| `refresh failed`, with another error | The source changed its format or its labels. | [Fix the mapping](add-a-source.md#fix-a-mapping): the raw store has the new files. For Leiden or EuRepoC, [take the new version](add-a-source.md#take-a-new-version-of-leiden-or-eurepoc). | Maintainer |
| `no successful fetch` | The source is down, moved, or refuses the download. | Open the site of the source. In an outage, wait; else correct the address in the adapter. | Nobody in an outage, else the maintainer |
| `no clean table`, or `no row in the clean table` | The first refresh of a new source failed. | On [a local store](add-a-source.md#how-a-source-runs), run `uv run tracker ingest eodi`, with the name of the source, to see the error. | Maintainer |

(stanford-and-euvsdisinfo)=
Only for Stanford and EUvsDisinfo:

| Text in the issue | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| `no new day stored` | The source is late, or the adapter misses its new days. | If the site of the source has newer days, read the last run of the job Data and correct the adapter. Else wait. | Nobody if it is late, else the maintainer |
| Stanford: `recording of the totals changed on <day>` | The table of Stanford changed how it records the cells with little traffic: the cells with a total of 1 or 2 appear or disappear. The text gives the day and the counts of that day and of the day before. No source explains the change. | Compare the layer of the newest days with the days before the change, against the rules of the GNSS layer (the bounds of the share, the mark for few aircraft, the days with data in the hover). Open a ticket when a rule no longer fits the data. The cause ends when 7 newer days are stored, about a week later when the source publishes each day. The issue then closes if no other cause remains. | Maintainer |
| `the source's own check failed` | A fault in a check that the source runs by itself. The other causes of the source stay. | Read the log of the job Data, step "Write the quality table and the run summary", for the error and its traceback, then correct the check. | Maintainer |
| Stanford: `certificate verify failed` | The certificate expired (the present one ends on 16 June 2027), or the server no longer sends its whole chain. | Read the chain with `openssl s_client -connect waas-nas.stanford.edu:443 -servername waas-nas.stanford.edu -showcerts`. Do not turn the check off: write to Stanford. | Maintainer |
| `EUVSDISINFO_API_URL` or `EUVSDISINFO_API_KEY`, with `not set` or a fault of its form | The secret is missing or badly copied. | [Set it again](#rotate-a-credential). | Maintainer |
| `euvsdisinfo cases`, then `connect`, `request` or `read`, also after `the full read stopped` | The server is down, has moved, or refuses the key. | In an outage, wait. Else [ask for the new address or a new key](#rotate-a-credential). | Nobody in an outage, else the maintainer |
| `the head read reached the page cap` | More new cases than one short read takes. | The next full read gets the missing cases. | Nobody |
| `the full read reached the page cap` | The list of cases is too long for one read. | Raise `MAX_FULL_PAGES` in [the module](autoapi/tracker/sources/euvsdisinfo/index.rst). | Maintainer |
| `the full read reached the time budget` | A slow server, or a longer list of cases. | The next run tries again. If the failure comes back, raise `FULL_BUDGET` in the same module, and keep the job Data under its time limit. | Nobody, the first time |

### Missing heartbeat

Only this mail shows that no run started.

1. If the last daily run is red or cancelled, correct it with the table [Data run](#data-run).
2. If no run started today, read the invocation log of the external scheduler. If GitHub
   refused its token, [create a new one](#rotate-a-credential).
3. If the last daily run is green, or only its job Heartbeat is red, copy the address from
   the monitor again and run `gh secret set HEARTBEAT_URL`.
4. Start the missed run: `gh workflow run data.yml -f scheduled=true`. The log of its job
   Heartbeat must say `Heartbeat sent`.

### Deploy

The failures of `deploy.yml`, which puts the app online after a merge that changes a file
of the image (the list `paths` of the workflow). No issue reports a red run, and there is no
manual start:

- After an outage or a wrong setting, re-run only the newest run. An older one puts its
  older code online.
- After a fix in the code, the merge starts a new run if it changes a file of the image.
  If it does not, the app waits for the next merge that does.

| Job and message | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| Any job: no answer, HTTP 5xx, a stop at the time limit, or `the lists differ` | An outage, or a base image that changed during the run. | Re-run the failed jobs. | Maintainer |
| Checks: any other failure | The merged code fails a check that its pull request passed. | [Fix the check](checks.md#fix-a-failed-check). | Maintainer |
| Docker image: red step "Fail on a critical finding that has a fix" | A package of the image has a critical vulnerability, and a corrected version exists. | The log names the package. For a Python package, run `uv lock --upgrade-package <name>` and merge the change. For a system package, re-run the failed jobs when `python:3.13-slim` has the fix. | Maintainer |
| Docker image: red step "Start the scanned image with no network" | The app does not start, or needs the network to start. | Read the log of the container in this step, then correct the code. | Maintainer |
| Docker image: red step "Log in to Docker Hub", "Publish the image with its provenance" or "Move latest to the attested image" | `DOCKERHUB_TOKEN` expired or cannot write, or `DOCKER_IMAGE` names another account. | [Create a new token](#rotate-a-credential) or correct [the variable](#settings), then re-run the failed jobs. | Maintainer |
| Docker image: any other red step | The image does not build, or a service gave a wrong answer. | Read the log of the step. For a build error, run `docker build .` and correct the cause. Else re-run the failed jobs. | Maintainer |
| Deploy to Render: `error: 404` | The address of the deploy hook is old or wrong. | Copy it from Render (Settings, Deploy Hook), run `gh secret set RENDER_DEPLOY_HOOK_URL`, then re-run the failed jobs. | Maintainer |
| Deploy to Render: `error: 400` | The Render service uses another Docker Hub repository than `DOCKER_IMAGE`. | Correct the wrong one, then re-run all the jobs. | Maintainer |
| Deploy to Render: `error: 409` | The service is suspended in Render. | Do as for [an app that does not open](#app), then re-run the failed jobs. | Maintainer |
| Deploy to Render: any other red step | The new image does not start on Render, or Render is slow. | Read the log of the last deploy in Render. If the image does not start, correct the code or [the settings of the service](#first-setup). If it is online now, re-run the failed jobs. | Maintainer |

The new image is online when the log of Deploy to Render says
`https://hybrid-tracker.onrender.com serves`, then its tag.

### GitHub Pages

The job is in `pages.yml`, and shows in the run that called it. It always builds the head of
`main`. After a fix, `gh workflow run pages.yml` starts only this job:

| Red step | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| Build the site | The Hub cannot be read, or no event passes the default filters. | After an outage, wait for the next run. Else run `uv run pybabel compile -d src/tracker/locales`, then `uv run tracker site` to see the error. | Nobody in an outage, else the maintainer |
| Deploy to GitHub Pages | A setting of the repository changed, or an outage. | In Settings, check that the source of Pages is GitHub Actions and that the environment `github-pages` accepts `main`. Then re-run the failed jobs. | Maintainer |
| Check that both pages answer | GitHub serves the new site late, or a language is missing. | If both languages of [the front page](https://tryph0n.github.io/hybrid-tracker/) open, re-run the failed jobs. Else read the log of "Build the site". | Maintainer |

### App

No alert reports these signs:

| You see | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| The app does not open after one minute | The service is suspended, for example because the [free hours or the bandwidth](https://render.com/docs/free) of the month are used up. Or the app stops at start. | Open the service in Render. If it is suspended, wait for the next month, take a paid plan, or resume it if somebody suspended it. Else read its log, and [put an earlier image back](#put-an-earlier-image-back). | Maintainer |
| A fault that came with the last deploy | The merged code. | [Put an earlier image back](#put-an-earlier-image-back). | Maintainer |
| Wrong data since the last data run | A source or an adapter. | [Show earlier data](#show-earlier-data). | Maintainer |
| The footer says that the data may be older than the published tables | The Hub does not answer, or `HYBRID_TRACKER_REVISION` names a revision that does not exist. | In an outage, wait: the app tries again each hour. Else correct the variable on the Render service. | Nobody in an outage, else the maintainer |
| A map shows its points on a plain colour, with no land, border or name | [OpenFreeMap](https://openfreemap.org), which serves the background, does not answer. | Wait: the points and the numbers are complete. If it lasts, check that the service still exists. | Nobody, the first time |

### Read the Docs

| You see | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| On a pull request, `docs/readthedocs.org:hybrid-tracker` and `Docs` are red | A warning in the docs: both build the same pages. | [Fix the check `Docs`](checks.md#fix-a-failed-check). | Maintainer |
| Only `docs/readthedocs.org:hybrid-tracker` is red, or the docs online miss a merged change | An outage, or a fault in `.readthedocs.yaml`. | Read the log in [Builds](https://app.readthedocs.org/projects/hybrid-tracker/builds/). After an outage, start the build again there. A pull request can merge without it. | Maintainer |

## Alerts

| Alert | Opens when | Closes when |
| --- | --- | --- |
| Issue `Pipeline run failed` | A job of `data.yml` fails or reaches its time limit, except Heartbeat and Close failure issue. | A daily run succeeds. |
| Issue `Source alert: <source>` | The quality check of a run finds a cause for the source. | A run finds no cause. |
| Mail of the heartbeat monitor | No ping came for 48 hours. A daily run sends one when Data, Hugging Face publish and Source alerts succeed. | The next ping comes. |

A failed download of a live source is not a cause by itself: the issue lists it apart, under
"Failed download". It becomes the cause `no successful fetch` when it lasts longer than
`MAX_FETCH_AGE_DAYS`, in `src/tracker/method.py`.

- A manual run without `scheduled=true` neither closes the failure issue nor sends the ping.
- The heartbeat shows that a run succeeded, not that each source is fresh.

## Run the data run by hand

```bash
gh workflow run data.yml                      # now, for example after a merge
gh workflow run data.yml -f scheduled=true    # a missed daily run
gh workflow run data.yml -f history=true      # with the older days of Stanford
```

The run worked when no job failed or was cancelled in Actions (a job that this run does not
need shows as skipped), and the run summary has no section "Sources whose refresh failed".

Start it on `main` only: the raw store [refuses another branch](decisions/0003-storage.md#access),
so Data fails and opens the failure issue. To try a branch, use
[a local store](add-a-source.md#how-a-source-runs).

## Roll back

Only the app has a roll back. The datasets and the front page keep a fault until the next
good publish. Nothing can be undone in the raw store, because it
[only grows](decisions/0003-storage.md#consequences).

### Put an earlier image back

1. In Actions, cancel each `deploy.yml` run that runs or waits: it would put the bad image
   back. Its change goes online with step 4.
2. In Render, open the Deploys page of the service and click Rollback next to the last good
   deploy ([Render docs](https://render.com/docs/rollbacks)). Until the next deploy, the app
   runs with the variables of that deploy, such as `HYBRID_TRACKER_REVISION`.
3. When the deploy is live, open the app: the fault must be gone. The
   [tag of its image](https://hybrid-tracker.onrender.com/app/static/version.txt) must have
   changed. If the fault is still there, roll back to the deploy before it. If no image
   removes it, re-run the newest `deploy.yml` run, then look for the cause in the
   [data](#show-earlier-data).
4. Undo the bad change with `git revert`, in a pull request. Merge it before any other change
   of a file of the image: the list `paths` of `deploy.yml`, which includes `README.md`.

Until the `deploy.yml` run of that merge is green, start no other deploy in Render, change no
variable there and re-run no earlier `deploy.yml` run. Each of them can put the bad image
back.

### Show earlier data

1. In Render, open the Environment page of the service. Set `HYBRID_TRACKER_REVISION` to a
   good tag or commit of
   [the dataset](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc/commits/main),
   then click "Save and deploy".
2. Open the app: the footer must give the commit and the date of that revision, with no
   notice.
3. [Fix the mapping](add-a-source.md#fix-a-mapping) or
   [correct the data by hand](add-a-source.md#correct-the-data-by-hand), then start a data
   run.
4. Unset it after a good publish: without the variable, the app follows `main` again.

## Rotate a credential

Each command asks for the value, so the value stays out of the history of the shell.

| Credential | New value | Where it goes | It works when |
| --- | --- | --- | --- |
| Docker Hub token | In Docker Hub, create a token with the permission Repo Read & Write. | `gh secret set DOCKERHUB_TOKEN` | The job Docker image publishes the next image. Then delete the old token. |
| Render deploy hook | In Render (Settings, Deploy Hook), click Regenerate hook. The old address stops at once. | `gh secret set RENDER_DEPLOY_HOOK_URL` | You re-run the job Deploy to Render of the newest `deploy.yml` run, and it is green. |
| Address or key of the EUvsDisinfo server | Ask EUvsDisinfo. | `gh secret set EUVSDISINFO_API_URL` or `gh secret set EUVSDISINFO_API_KEY` | After `gh workflow run data.yml`, the run summary does not name `euvsdisinfo` under "Sources whose refresh failed". |
| Heartbeat address | In the monitor, create a new heartbeat or a new address. | `gh secret set HEARTBEAT_URL` | After `gh workflow run data.yml -f scheduled=true`, the log of the job Heartbeat says `Heartbeat sent`. |
| Token of the external scheduler | In GitHub, before the old one expires, create a fine-grained token for this repository only, with the permission "Actions: write". | In the scheduler, not in the repository. | The next daily run starts at [its time](high-level-design.md#runs). |

Hugging Face has no token to rotate, because the jobs publish through a
[Trusted Publisher](#first-setup).

## Settings

In the GitHub repository, Settings, Secrets and variables, Actions:

| Name | Kind | Value |
| --- | --- | --- |
| `DOCKER_IMAGE` | Variable | The public Docker Hub repository, `sambot961/hybrid-tracker`. The part before `/` is the login of the token. |
| `DOCKERHUB_TOKEN` | Secret | An access token of that login. |
| `RENDER_DEPLOY_HOOK_URL` | Secret | The deploy hook of the Render service. |
| `EUVSDISINFO_API_URL` | Secret | The address of the EUvsDisinfo server, which starts with `https://`. |
| `EUVSDISINFO_API_KEY` | Secret | The access key of the EUvsDisinfo server. |
| `HEARTBEAT_URL` | Secret | The ping address of the heartbeat monitor. |

Never write the value of a secret in the repository, a log or an issue. Without
`DOCKER_IMAGE`, `RENDER_DEPLOY_HOOK_URL` or `HEARTBEAT_URL`, the job that uses it does nothing
and no run is red.

### First setup

To set up an outside service again:

1. Hugging Face: create the private dataset `sam-bot/hybrid-tracker-raw` and the public
   datasets `sam-bot/europe-hybrid-incidents` and `sam-bot/europe-hybrid-incidents-nc`. In
   the settings of each one, add a
   [Trusted Publisher](https://huggingface.co/docs/hub/trusted-publishers) for GitHub Actions
   with the repository `tryph0n/hybrid-tracker`, the branch `main`, the workflow `data.yml`
   and no other claim. After a rename of one of the three, delete it and add it again.
2. Docker Hub: create the public repository and a token, set `DOCKER_IMAGE` and
   `DOCKERHUB_TOKEN`, and let one run of `deploy.yml` push the image.
3. Render: create a web service from the image
   `docker.io/sambot961/hybrid-tracker:latest` on the free plan, with `PORT=8501` and the
   health check path `/_stcore/health`. Then set `RENDER_DEPLOY_HOOK_URL`.
4. Read the Docs: import the repository as the project `hybrid-tracker` and turn on the
   builds of pull requests. The rest is in `.readthedocs.yaml`.
5. Heartbeat monitor: on OpenStatus, create a heartbeat with a period of 1 day and a grace of
   1 day, then set `HEARTBEAT_URL`. Run `gh workflow run data.yml -f scheduled=true` once,
   because the monitor sends no mail before its first ping.
6. External scheduler: each day at [the time of the daily run](high-level-design.md#runs),
   start `data.yml` on `main` with the input `scheduled` set to `true`. Its token is in
   [Rotate a credential](#rotate-a-credential).

## Security

To check that a workflow of this repository built an image of the app, run this command with
GitHub CLI 2.49 or later:

```bash
gh attestation verify oci://index.docker.io/sambot961/hybrid-tracker:latest \
  --repo tryph0n/hybrid-tracker
```

When you change a workflow:

- Pin each action to the full commit of its version, with the version in a comment:
  `actions/checkout@<commit> # v7.0.1`. To find the commit, run
  `gh api repos/actions/checkout/commits/v7.0.1 --jq .sha`. Dependabot then updates both.
- Set `persist-credentials: false` on each `actions/checkout`, so that the token of the job
  does not stay on the runner for the later steps. If a step needs it, name that step in a
  comment.
- Give `GH_TOKEN` only to the steps that run `gh`. Set it for a whole job only when the job
  has one step.

After a change of the uv version in the `Dockerfile`, move the pin of the build backend to the
same version:

1. In `pyproject.toml`, set the version of `uv_build` in `build-constraint-dependencies`, with
   the `sha256` of each wheel from `https://pypi.org/pypi/uv-build/<version>/json`. The range
   in `[build-system]` must hold this version, or every build stops.
2. Run `uv lock`, then commit `pyproject.toml` and `uv.lock` with the `Dockerfile`.

In the security settings of the repository, these stay on: private vulnerability reporting, the
dependency graph, Dependabot alerts, security updates and grouped security updates, secret
scanning with push protection, and the default setup of code scanning for Python and Actions.
Do not add a CodeQL workflow: GitHub blocks its results while the default setup is on.

Answer a report of a vulnerability within 7 days, as
[`SECURITY.md`](https://github.com/tryph0n/hybrid-tracker/blob/main/SECURITY.md) promises. The
reports are in the Security tab of the repository.
