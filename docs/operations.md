# Operations

Find what to do when an alert arrives or a run is red.

## When something fails

Start from what you see:

| You see | First action | Fix |
| --- | --- | --- |
| An issue `Pipeline run failed` | Open the last run that the issue links, and find the red job. | [Data run](#data-run) |
| An issue `Source alert: <source>` | Read the causes in the last comment. The run stays green, and the other sources are not affected. | [Source alert](#source-alert) |
| A mail of the heartbeat monitor | No daily run sent its ping. Open the list of runs of `data.yml` in Actions. | [Missing heartbeat](#missing-heartbeat) |
| A red run of `deploy.yml` | No issue reports it. After an outage or a wrong setting, re-run the failed jobs, because `deploy.yml` has no manual start. | [Fix a failed deploy](maintainer.md#fix-a-failed-deploy-or-docs-build) |
| A red job GitHub Pages, in any run | Find its red step. | [GitHub Pages](#github-pages) |
| A run summary that asks for a tag | Take the version and the commit from the summary. The publish itself succeeded. | [Create the tag by hand](versions.md#create-a-tag-by-hand) |
| A red check on a pull request | Open the log of the check. | [Fix a failed check](checks.md#fix-a-failed-check) |
| A broken required check that blocks its own fix | As an admin of the repository, turn the ruleset off for the time of the fix. | [Merge the fix](checks.md#merge-a-fix-when-a-required-check-is-broken) |

## Runbook

Open the log of the red job and look for its message below. When the cause is outside the
code, use "Re-run failed jobs" in Actions. When the cause is in the code, merge the fix and
[start a new run](#run-the-data-run-by-hand): a re-run uses the old commit.

### Data run

These are the failures of `data.yml`:

| Job and message | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| Any job: no answer, HTTP 5xx, or a stop at the time limit | An outage or a slow service. | The next daily run does the work again. If the failure comes back, find the slow or failing step in the log. | Nobody, the first time |
| Data: `refused with HTTP 409` or `412` | Another write to the raw store during the run. | Re-run the failed jobs, or wait for the next daily run. | Nobody |
| Data: `refused with HTTP 403` | The private storage of the account may be full. | Look at the storage in the settings of the account. If it is full, take a plan with more storage: a deletion frees nothing, because the raw store [only grows](decisions/0003-storage.md#consequences). | Maintainer |
| Data or Hugging Face publish: `invalid_grant` | The Trusted Publisher of the dataset is missing, or names another repository, branch or workflow. | Correct it in the settings of the dataset ([values](maintainer.md#settings)), then re-run the failed jobs. | Maintainer |
| Data: red step "Build the published tables" | A fault in an adapter, or a line of `curation/` that names a missing event. | The error names the table, the column or the event. Run `TRACKER_STORE=hf uv run tracker build` to see it on the same data, then correct the code or [the line](add-a-source.md#correct-the-data-by-hand). | Maintainer |
| Hugging Face publish: `Read-back failed`, or a refused commit | The Hub did not keep a file of the upload, or had an outage. | The next run sends only what differs. Until then, `main` of the dataset can hold new month files next to the old tables, or the new tables with no tag. | Nobody, the first time |
| Stanford history: any error | The server of Stanford did not answer, or the job reached its time limit. | [Start the job again](add-a-source.md#fetch-the-older-days-of-stanford). The next daily run closes the issue, but does not start this job. | Maintainer |
| Documented examples: `Example <n> of load-the-data.md` and `fails` | A package, the Hub or the data changed. The publish went on. | Run `uv run python scripts/check_examples.py`, then correct the page or the data. If only the warning `the service gives no answer` comes back each day, remove the section [HTTP requests](load-the-data.md#http-requests). | Maintainer |

### GitHub Pages

The job is in `pages.yml`, and shows in the run that called it:

| Red step | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| Build the site | The Hub cannot be read, or no event passes the default filters. | After an outage, wait for the next run. Else run `uv run pybabel compile -d src/tracker/locales`, then `uv run tracker site` to see the error. | Nobody in an outage, else the maintainer |
| Deploy to GitHub Pages | A setting of the repository changed, or an outage. | In Settings, check that the source of Pages is GitHub Actions and that the environment `github-pages` accepts `main`. Then re-run the failed jobs. | Maintainer |
| Check that both pages answer | GitHub serves the new site late, or a language is missing. | Open [the front page](https://tryph0n.github.io/hybrid-tracker/). If both languages open, re-run the failed jobs. Else read the log of "Build the site". | Maintainer |

### Source alert

Look for the text of the issue in this table. After a fix in the code, the issue closes at
the first run that finds no cause:

| Text in the issue | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| `refresh failed`, with two totals: `380 events, 431 before` | An outage of the source, or a real correction. | [Check the drop](add-a-source.md#accept-a-real-drop-of-rows) before you accept it. | Maintainer |
| `refresh failed`, with another error | The source changed its format or its labels. | [Fix the mapping](add-a-source.md#fix-a-mapping). The new files are in the raw store, so nothing is lost. For Leiden or EuRepoC, [take the new version](add-a-source.md#take-a-new-version-of-leiden-or-eurepoc). | Maintainer |
| `no successful fetch` | The source is down, moved, or refuses the download. | Open the site of the source. In an outage, wait. Else correct the address in the adapter. | Nobody in an outage, else the maintainer |
| `no new day stored` | Stanford or EUvsDisinfo is late. | Look for newer days on the site of the source. If it has none, wait. | Nobody |
| `no clean table`, or `no row in the clean table` | The first refresh of a new source failed. | On [a local store](add-a-source.md#how-a-source-runs), run `uv run tracker ingest eodi`, with the name of the source, to see the error. | Maintainer |

Stanford and EUvsDisinfo also have cases of their own:

| Text in the issue | Likely cause | Action | Who acts |
| --- | --- | --- | --- |
| Stanford: `certificate verify failed` | The certificate expired (the present one ends on 16 June 2027), or the server no longer sends its whole chain. | Read the chain with `openssl s_client -connect waas-nas.stanford.edu:443 -servername waas-nas.stanford.edu -showcerts`. Do not turn the check off: write to Stanford. | Maintainer |
| `EUVSDISINFO_API_URL` or `EUVSDISINFO_API_KEY`, with `not set` or a fault of its form | The secret is missing or badly copied. | [Set it again](maintainer.md#rotate-a-credential). | Maintainer |
| `euvsdisinfo cases`, then `connect`, `request` or `read` | The server is down, or refuses the key. | The text ends with the error of the server. For a refused key, [ask for a new one](maintainer.md#rotate-a-credential). Else wait. | Nobody in an outage, else the maintainer |
| `the head read reached the page cap` | More new cases than one short read takes. | The next full read gets the missing cases. | Nobody |
| `the full read stopped`, or `the full read reached` | A failed call, a slow server or a longer list of cases. | The next run tries again. If the failure comes back, raise `MAX_FULL_PAGES` or `FULL_BUDGET` in [the module](autoapi/tracker/sources/euvsdisinfo/index.rst), and keep the job Data under its time limit. | Nobody, the first time |

### Missing heartbeat

The mail also comes when no run started, and then no issue shows it.

1. If the last daily run is red, correct it with the table [Data run](#data-run).
2. If no run started today, read the invocation log of the external scheduler. If GitHub
   refused its token, [create a new one](maintainer.md#rotate-a-credential).
3. If the last daily run is green, or only its job Heartbeat is red, copy the address from
   the monitor again and run `gh secret set HEARTBEAT_URL`.
4. Start the missed run: `gh workflow run data.yml -f scheduled=true`. The log of its job
   Heartbeat must say `Heartbeat sent`.

## Alerts

These three alerts tell you that the data does not refresh:

| Alert | Opens when | Closes when |
| --- | --- | --- |
| Issue `Pipeline run failed` | A job of `data.yml` fails or reaches its time limit, except Heartbeat. A new failure adds a comment to the open issue. | A daily run succeeds. |
| Issue `Source alert: <source>` | The quality check of a run finds a cause for the source. Each later run that finds one adds a comment. | A run finds no cause. |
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

The run worked when each job is green in Actions and the run summary has no section
"Sources whose refresh failed".

Start it on `main` only. The raw store refuses a run of another branch
([record 0003](decisions/0003-storage.md)), so the job Data fails and opens the failure
issue. To try a branch, use [a local store](add-a-source.md#how-a-source-runs).

## Security

To check that `deploy.yml` of this repository built an image of the app, run this command
with GitHub CLI 2.49 or later:

```bash
gh attestation verify oci://index.docker.io/sambot961/hybrid-tracker:latest \
  --repo tryph0n/hybrid-tracker
```

The [security rules](maintainer.md#security) for a change of the workflows are in the
maintainer guide.
