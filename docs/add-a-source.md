# Add or change a source

Add a dataset to the project, or correct and refresh one that it already has. The
high-level design explains [the kinds of source](high-level-design.md#sources).

## Add a source

Do these steps in this order, in one pull request. The tests do not find every missed
step, so go through all of them.

### Check the licence

No test can read a licence, so this comes before any code.

- [ ] Read the licence on the site of the source. It must let the project publish the
  data again under CC BY 4.0 (family `open`) or CC BY-NC 4.0 (family `nc`).
- [ ] If it does not, ask for a written permission. Record the request in
  [Permission requests](permissions.md) and the source in
  [Waiting for permission](sources.md#waiting-for-permission). The app shows the tables
  "Waiting for permission" and "Not used" from
  `src/tracker/display/unused_sources.py`, so make each change of a row there too. Wait
  for a yes before you go on.
- [ ] Add the source to the table [In the data](sources.md#in-the-data), with the page
  that states its licence. You choose its key in the next step.

### Write the adapter

The adapter is the module `src/tracker/sources/<name>.py`, which downloads the files
of the source and maps them to the [columns of the data](data-dictionary.md).
[`tracker.sources.base`](autoapi/tracker/sources/base/index.rst) says what each method
must do.

- [ ] Choose the key: lowercase, and neither `live` nor `static`. It names the module
  and starts the `event_id` of each event, so it cannot change after the first publish.
- [ ] Start from the closest module: `eodi.py` for a live source of events, `leiden.py`
  for a static one, `stanford.py` for a context source.
- [ ] Use the network in `extract` only. `normalize` reads the stored files, so that a
  mapping fix can be replayed with no download.
- [ ] Stop on a label that the mapping does not know: raise an error, or leave the cell
  empty so that the validation refuses it. A label that the source adds later then
  never enters the data without a review.
- [ ] Leave out the rows before `SCOPE_START` and those that the
  [inclusion rule](decisions/0002-schema-v2.md#inclusion-rule) keeps out. No check
  finds them.
- [ ] If the clean table holds the names of actors as the source writes them, add the
  source to `RAW_NAME_RESOLVERS` in `src/tracker/pipeline/build.py`. A raw name can be
  the name of a person, and the build publishes it when no function replaces it.
- [ ] If a context source publishes once a week or less often, set
  `max_new_day_age_days` to more days than its interval. With the default of 7 days, it
  opens a false alert.
- [ ] If the adapter needs a new package, run
  `uv add --group pipeline <package>==<version>`. Import the package inside the function
  that uses it: the app imports each adapter, and its image has no `pipeline` group.

### Register the source

The registry is `SOURCES` in `src/tracker/sources/__init__.py`. The class
[`Source`](autoapi/tracker/sources/index.rst) says what each field holds.

- [ ] Import the module and add its `Source` entry. The order of the entries matters
  when two sources record the same incident: the first one gives its date, its place and
  its `cluster_id`. Write the reason for the order in a comment at the entry.
- [ ] Set `gap_reason` for a static source, and for a live source that publishes with a
  delay. No test finds a live source that lacks it.
- [ ] Set `refresh` if the text "Daily refresh" or "Frozen snapshot" is wrong for the
  source.
- [ ] Add each new domain, category, status or attribution value to
  `src/tracker/schema.py` and `src/tracker/display/labels.py`. A status or an
  attribution value also goes in
  [Reading the data](data-dictionary.md#reading-the-data).
- [ ] Give a new domain a colour in both palettes of `labels.py`. No command checks that
  a colour-blind reader can tell it from the others: use the method of
  [record 0005](decisions/0005-pages-and-design.md). A chart holds
  [eight series at most](decisions/0005-pages-and-design.md#design-rules) and there are
  eight domains, so a ninth one first needs a change of that rule.

### Test the source

- [ ] If the source needs a secret, export it in your shell, as a variable of the form
  `<NAME>_API_KEY`.
- [ ] Run the source on a local store, with the commands of
  [How a source runs](#how-a-source-runs). Read its events, and the clusters that join
  them to another source. Commit no data file.
- [ ] For a source of events, add a few stored rows in
  `tests/fixtures/events/<name>.csv`. Add its recorded files to `recorded_payloads()`
  and `recorded_answers()` in `tests/conftest.py`.
- [ ] Write `tests/test_<name>.py` for the mapping rules and the stop on an unknown
  label. For a source of events, `tests/test_source_contract.py` already checks the
  key, the ids, the dates, the columns and `normalize` without a network.
- [ ] If the source records the same incidents as another one, label pairs of events by
  hand in `tests/fixtures/dedup_pairs_<name>.csv` and write the result in the docstring of the test that reads them.

### Describe the source

The tests check the credit, the translations, and which texts of the page Data and method
show: the source has its section there, and a text that names it hides when it has no
published rows. They do not check what a text says.

- [ ] Add a row to the source table of `README.md`, and the credit to its section
  "Licence and credits". The cards of the datasets take the credit from the registry.
- [ ] If the project changes more than the form of the data, say so in that section and in
  `modified_lines` of `src/tracker/pipeline/card.py`. CC BY asks for it.
- [ ] Add the source to the [Sources](high-level-design.md#sources) section of the
  high-level design.
- [ ] Write the section of the source for the page Data and method, in
  `src/app/source_texts/<name>.py`. Start from `eodi.py` for a source of events, or from
  `stanford.py` for a context source. `SourceText` in `base.py` says what each part
  holds. Give each part a link to a page where a reader can check it.
- [ ] Add its function `text` to `SOURCE_TEXTS` in the `__init__.py` of that folder. Add the
  module and that of the adapter to `DASHBOARD_MODULES` in `src/start.py`.
- [ ] For a source of events, say in `source_places` of `src/app/data_places.py` what it
  gives as the place of an event.
- [ ] In each text of that page, write the keys of the sources that it names. The page
  shows the text only when all of them have published rows. The tests find a source by
  its short name: if a text uses another name for it, add that name to `OTHER_NAMES` in
  `tests/test_data_page_sources.py`.
- [ ] Add its [known limits](data-dictionary.md#known-limits) to the data dictionary, and
  to `src/app/data_limits.py` for the page Data and method, with the number of rows that
  each rule leaves out.
- [ ] If its texts can name a person, say so in `personal_information_section` of
  `card.py`.
- [ ] For a context source, describe the table in the
  [data dictionary](data-dictionary.md) and in the `CONTEXT_` constants and
  `context_section` of `card.py`.
- [ ] If the source gives a layer of the points map, add it to `LAYERS` in
  `src/tracker/display/layers.py`: the front page then names it, and its link opens
  the dashboard map with the layer on (`layer=<name>`). The layer also needs its own
  toggle in `src/app/where.py`, because the list does not draw it. Check the link
  and the toggle in the pull request.
- [ ] If the project covers more than before, for example an earlier year, correct the
  sentence that describes it: `PROJECT_SENTENCE` in `src/tracker/display/pages.py`,
  `INTRO` in `card.py`, `pyproject.toml`, `README.md` and the data dictionary.
- [ ] If the source brings the first events of a domain to a family, add a tag for the
  domain to `TAGS` in `card.py`.
- [ ] Translate each new text of the app:
  [Change a text](app.md#change-a-text).

### Publish the source

- [ ] If the source needs a secret, add it to the repository secrets, to the step "Refresh
  live sources" of `data.yml`, to the [Settings](operations.md#settings) table and to
  [the list of secrets](high-level-design.md#trust-boundaries-and-permissions). Say how
  to renew it in [Rotate a credential](operations.md#rotate-a-credential). Never write its
  value in the repository, a log or an issue.
- [ ] Raise the minor number of `SCHEMA_VERSION`, with the card entries and the
  `Data-Version` trailer: [Raise the data version](versions.md#raise-the-data-version).
- [ ] [Run the checks](checks.md). None of them downloads from a source.
- [ ] After the merge,
  [run the data run by hand](operations.md#run-the-data-run-by-hand). Its summary gives
  the number of rows of the source, or the error that stopped it.

## How a source runs

`tracker ingest` downloads the files of a source, keeps them as served in the private
raw store, then maps them to a clean table. A mapping fix replays the stored files, so
it needs no download. The ingest refuses a refresh that loses more than 5% of the
stored events. A source that fails keeps its last clean table and does not stop the
others. [Alerts](operations.md#alerts) says when an issue reports the failure.

Choose the raw store before you run a command. This one is a local folder:

```bash
export TRACKER_STORE=local TRACKER_STORE_DIR=/tmp/raw-store
```

With `TRACKER_STORE=hf`, a command reads and writes the store of the published data. It
needs `uv run hf auth login`, with an account that can write to the store.

These are the commands that you run by hand:

| Command | What it does | Downloads |
| --- | --- | --- |
| `uv run tracker ingest live` | Refresh every live source | yes |
| `uv run tracker ingest static --if-missing` | Get the static sources, the town names and the threat groups that the store lacks | yes |
| `uv run tracker ingest <name>` | Refresh one source or one reference file, for example `eodi` or `geonames` | yes |
| `uv run tracker rebuild <name>` | Write the clean table of a source again from its stored files; with no name, of every source | no |
| `uv run tracker build` | Write the published tables of each licence family in `build/` | no |
| `uv run tracker quality` | Compare each source with its last run, and list its problems | no |

A build needs the town names and the threat groups, so start a new store with the
second command. A local run of EUvsDisinfo needs
[its two variables](operations.md#settings). The data run also uses `history`,
`publish`, `alerts` and `site`: see
[the command of each job](architecture.md#commands-of-the-data-run).

## Fix a mapping

1. On a local store, run `uv run tracker ingest <name>` with the code of `main`. Keep a
   copy of the clean table, `clean/<name>.parquet` in the folder of the store (a context
   source has month files in `clean/<name>/`).
2. Correct the adapter and add a test for the case.
3. Run `uv run tracker rebuild <name>` and compare the two tables. Both come from the same
   files, so each difference comes from your fix.
4. Raise the patch number of `SCHEMA_VERSION`:
   [Raise the data version](versions.md#raise-the-data-version).
5. After the merge, run `TRACKER_STORE=hf uv run tracker rebuild <name>`, then
   [the data run](operations.md#run-the-data-run-by-hand).

If the fix removes more than 5% of the events on purpose, add `--allow-shrink` to
`rebuild`.

## Accept a real drop of rows

The ingest refused a refresh with an error such as `eodi: 380 events, 431 before`. The
refused files are in the raw store.

1. Check on the site of the source that the rows are really gone. An outage of the source
   is more likely than a correction, and it ends without you.
2. Run `TRACKER_STORE=hf uv run tracker rebuild <name> --allow-shrink`.
3. [Run the data run by hand](operations.md#run-the-data-run-by-hand). The error leaves
   the run summary when the refresh succeeds.

## Take a new version of Leiden or EuRepoC

The ingest of a static source stops when the version, or the licence, is not the one that
the project reviewed.

1. Read the licence of the new version. If it changed, stop: the published rows carry the
   old one.
2. Follow the docstring of the module:
   [`leiden`](autoapi/tracker/sources/leiden/index.rst) or
   [`eurepoc`](autoapi/tracker/sources/eurepoc/index.rst). It names the constants to
   change and the labels to read.
3. On a local store, run `uv run tracker ingest <name>`. Compare the new clean table with
   the old one, `clean/<name>.parquet` in the published raw store
   (`sam-bot/hybrid-tracker-raw`).
4. Write the new version in the docstring and in the credit of `README.md`. In
   [In the data](sources.md#in-the-data), write the day on which you read the licence
   and, for EuRepoC, the new version and its link.
5. Read the section of the source for the page Data and method again, in
   `src/app/source_texts/<name>.py`. Its quotes, its rules and its links to the documents
   of the source belong to one version. Read also what the page says of the source in
   `src/app/data_limits.py` (measured counts) and `src/app/data_places.py` (places).
6. If the years or the address of the dataset change, correct them in the registry and in
   the source table of `README.md`.
7. After the merge, run `TRACKER_STORE=hf uv run tracker ingest <name>`, because the data
   run downloads a static source only once. Then
   [run the data run by hand](operations.md#run-the-data-run-by-hand).

## Refresh the town names

GeoNames changes each day, but the data run downloads it only once. Run
`TRACKER_STORE=hf uv run tracker ingest geonames`: the next build reads the new file.

## Take newer threat groups

The names of the threat groups come from one commit of the
[MISP galaxy](https://github.com/MISP/misp-galaxy/commits/main/clusters/threat-actor.json).

1. Set `COMMIT` in `src/tracker/reference/actors.py`, and the date in its docstring.
2. Set `SHA256` to the digest of the file at this commit:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/MISP/misp-galaxy/<commit>/clusters/threat-actor.json | sha256sum
   ```

3. On a local store, run `uv run tracker ingest misp_galaxy`, then `uv run tracker build`.
   Compare the new `threat_actors` table with the published one.
4. After the merge, run `TRACKER_STORE=hf uv run tracker ingest misp_galaxy`, then
   [the data run](operations.md#run-the-data-run-by-hand).

## Fetch the older days of Stanford

The data run adds only the days after the stored ones. The job Stanford history gets the
days before them, back to 1 January 2022. Start it only when the published raw store
lacks these days, for example a new store.

1. Run `gh workflow run data.yml -f history=true`. The job starts after the job Data.
2. If the job stops before the end, for example at its limit of 60 minutes, run it again.
   It goes on from the oldest stored day.
3. Wait for the next data run, which publishes the days.

## Correct the data by hand

Some corrections are in a file of `curation/`, not in the code. Change them in a pull
request that gives the reason:

| File | What a line does | Takes effect at |
| --- | --- | --- |
| `merges.csv` | Joins two events that record one incident, with the reason. Only CEDB can have [several rows in one incident](decisions/0004-deduplication.md#one-cyber-incident) | the next build |
| `splits.csv` | Separates two events that the match rule joins, with the reason | the next build |
| `actors.csv` | Gives the country of a threat group that the MISP galaxy leaves without one, with the page and its exact words | the next build |
| `eurepoc_starts.csv` | Keeps a EuRepoC campaign that starts before 2022 but was active later, and, with a date and a precision, sets the start of an incident from its title, with the reason | the next ingest of `eurepoc` |
| `cyber_places.csv` | Gives the area or the state of a CEDB or EuRepoC row that names no target country, with the reason. When the source later gives a target, the source wins and the log names the line to remove. A line for a CEDB row that the workbook no longer has gives a warning; a line for an unknown EuRepoC incident stops the ingest | the next ingest of `cedb` and `eurepoc` |
| `cedb_title_actors.csv` | Lets the description of the Cyber Events Database be the title of the events of one actor. A value that can name a person [stays out](autoapi/tracker/sources/cedb/index.rst) | the next ingest of `cedb` |

The build stops when a line of `merges.csv` or `splits.csv` names an event that the data
no longer has. Correct or remove that line. For a CEDB event, the build gives a warning
that names the file and the line, and goes on without that line: remove it. When several
lines name this event, first join the events that remain with a new line, because they no
longer form one incident. A line of a source that has no table in the build is ignored.
The two lists of the sources with these exceptions are `SEVERAL_ROWS_SOURCES` in
`tracker.schema` and `VANISHING_SOURCES` in `tracker.pipeline.dedup`.
