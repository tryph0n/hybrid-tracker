# Operations

Find what to do when an alert arrives or a run is red.

## When something fails

Start from what you see:

| You see | First action | Fix |
| --- | --- | --- |
| An issue `Pipeline run failed` | Open the last run that the issue links, and find the job that failed or was cancelled. | [Data run](#data-run) |
| An issue `Source alert: <source>` | Read the causes in the last comment, or in the issue when it has none. The run stays green. | [Source alert](#source-alert) |
| A mail of the heartbeat monitor | No daily run sent its ping. Open the list of runs of `data.yml` in Actions. | [Missing heartbeat](#missing-heartbeat) |
| A red run of `deploy.yml` | No issue reports it. After an outage or a wrong setting, re-run the failed jobs, because `deploy.yml` has no manual start. | [Fix a failed deploy](maintainer.md#fix-a-failed-deploy-or-docs-build) |
| A red job GitHub Pages, in any run | Find its red step. | [GitHub Pages](#github-pages) |
| A run summary that asks for a tag | Take the version and the commit from the summary. The publish itself succeeded. | [Create the tag by hand](versions.md#create-a-tag-by-hand) |
| A red check on a pull request | Open the log of the check. | [Fix a failed check](checks.md#fix-a-failed-check) |
| A broken required check that blocks its own fix | As an admin of the repository, turn the ruleset off for the time of the fix. | [Merge the fix](checks.md#merge-a-fix-when-a-required-check-is-broken) |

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
| Data or Hugging Face publish: `invalid_grant` | The Trusted Publisher of the dataset (for Data, the raw store) is missing, or names another repository, branch or workflow. | Correct it in the settings of the dataset ([values](maintainer.md#settings)), then re-run the failed jobs. | Maintainer |
| Data: red step "Build the published tables" | A fault in an adapter, or a line of `curation/` that names a missing event. | [Sign in](add-a-source.md#how-a-source-runs), then run `TRACKER_STORE=hf uv run tracker build` to see the error on the same data. Correct the code or [the line](add-a-source.md#correct-the-data-by-hand). | Maintainer |
| Hugging Face publish: `Read-back failed`, or a refused commit | The Hub did not keep a file of the upload, or had an outage. | The next run sends only what differs. If the failure comes back, compare the files on the Hub with the artifact `published-tables` of the run. | Nobody, the first time |
| Stanford history: any error, or a stop at the time limit | The server of Stanford is slow or down. | [Start the job again](add-a-source.md#fetch-the-older-days-of-stanford). The next daily run closes the issue, but does not start this job. | Maintainer |
| Documented examples: `Example <n> of load-the-data.md` and `fails` | A package, the Hub or the data changed. The publish went on. | Run `uv run python scripts/check_examples.py`, then correct the page or the data. | Maintainer |
| Documented examples: only the warning `the service gives no answer` | An outage or the end of the [dataset viewer](https://huggingface.co/docs/dataset-viewer/index). | If it comes back each day, check that the service still exists. If not, remove the section [HTTP requests](load-the-data.md#http-requests). | Nobody, the first time |

After a publish that stops halfway, `main` of the dataset can hold new month files next to
the old tables, or the new tables with no tag, until the next run.

### GitHub Pages

The job is in `pages.yml`, and shows in the run that called it. It always builds the head of
`main`. After a fix, `gh workflow run pages.yml` starts only this job:

| Red step | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| Build the site | The Hub cannot be read, or no event passes the default filters. | After an outage, wait for the next run. Else run `uv run pybabel compile -d src/tracker/locales`, then `uv run tracker site` to see the error. | Nobody in an outage, else the maintainer |
| Deploy to GitHub Pages | A setting of the repository changed, or an outage. | In Settings, check that the source of Pages is GitHub Actions and that the environment `github-pages` accepts `main`. Then re-run the failed jobs. | Maintainer |
| Check that both pages answer | GitHub serves the new site late, or a language is missing. | If both languages of [the front page](https://tryph0n.github.io/hybrid-tracker/) open, re-run the failed jobs. Else read the log of "Build the site". | Maintainer |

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
| Stanford: `certificate verify failed` | The certificate expired (the present one ends on 16 June 2027), or the server no longer sends its whole chain. | Read the chain with `openssl s_client -connect waas-nas.stanford.edu:443 -servername waas-nas.stanford.edu -showcerts`. Do not turn the check off: write to Stanford. | Maintainer |
| `EUVSDISINFO_API_URL` or `EUVSDISINFO_API_KEY`, with `not set` or a fault of its form | The secret is missing or badly copied. | [Set it again](maintainer.md#rotate-a-credential). | Maintainer |
| `euvsdisinfo cases`, then `connect`, `request` or `read`, also after `the full read stopped` | The server is down, has moved, or refuses the key. | In an outage, wait. Else [ask for the new address or a new key](maintainer.md#rotate-a-credential). | Nobody in an outage, else the maintainer |
| `the head read reached the page cap` | More new cases than one short read takes. | The next full read gets the missing cases. | Nobody |
| `the full read reached the page cap` | The list of cases is too long for one read. | Raise `MAX_FULL_PAGES` in [the module](autoapi/tracker/sources/euvsdisinfo/index.rst). | Maintainer |
| `the full read reached the time budget` | A slow server, or a longer list of cases. | The next run tries again. If the failure comes back, raise `FULL_BUDGET` in the same module, and keep the job Data under its time limit. | Nobody, the first time |

### Missing heartbeat

Only this mail shows that no run started.

1. If the last daily run is red or cancelled, correct it with the table [Data run](#data-run).
2. If no run started today, read the invocation log of the external scheduler. If GitHub
   refused its token, [create a new one](maintainer.md#rotate-a-credential).
3. If the last daily run is green, or only its job Heartbeat is red, copy the address from
   the monitor again and run `gh secret set HEARTBEAT_URL`.
4. Start the missed run: `gh workflow run data.yml -f scheduled=true`. The log of its job
   Heartbeat must say `Heartbeat sent`.

## Alerts

| Alert | Opens when | Closes when |
| --- | --- | --- |
| Issue `Pipeline run failed` | A job of `data.yml` fails or reaches its time limit, except Heartbeat and Close failure issue. | A daily run succeeds. |
| Issue `Source alert: <source>` | The quality check of a run finds a cause for the source. | A run finds no cause. |
| Mail of the heartbeat monitor | No ping came for 48 hours. A daily run sends one when Data, Hugging Face publish and Source alerts succeed. | The next ping comes. |

A failed download of a live source is not a cause by itself: the issue lists it apart, under
"Failed download". It becomes the cause `no successful fetch` when it lasts longer than
`MAX_FETCH_AGE_DAYS`, in `src/tracker/pipeline/quality.py`.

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

## Security

To check that a workflow of this repository built an image of the app, run this command with
GitHub CLI 2.49 or later:

```bash
gh attestation verify oci://index.docker.io/sambot961/hybrid-tracker:latest \
  --repo tryph0n/hybrid-tracker
```

For a change of a workflow, see the [security rules](maintainer.md#security).
