# Add or change a source

Add a dataset to the project, or correct and refresh one that it already has. The
high-level design explains [the kinds of source](high-level-design.md#sources).

## How a source runs

`tracker ingest` downloads the files of a source, keeps them as served in the private
raw store, then maps them to a clean table. A mapping fix replays the stored files, so
it needs no download. The ingest refuses a refresh that loses more than 5% of the
stored events. A source that fails keeps its last clean table and does not stop the
others, and [an alert issue](maintainer.md#alerts) reports it.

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
[its two variables](maintainer.md#settings). The data run also uses `history`,
`publish`, `alerts` and `site`: see
[the command of each job](architecture.md#commands-of-the-data-run).

## Fix a mapping

1. On a local store, run `uv run tracker ingest <name>` with the code of `main`. Keep a
   copy of the clean table, `clean/<name>.parquet` in the folder of the store.
2. Correct the adapter and add a test for the case.
3. Run `uv run tracker rebuild <name>` and compare the two tables. Both come from the same
   files, so each difference comes from your fix.
4. Raise the patch number of `SCHEMA_VERSION`:
   [Change the schema](maintainer.md#change-the-schema).
5. After the merge, run `TRACKER_STORE=hf uv run tracker rebuild <name>`, then
   [the data run](maintainer.md#run-the-data-run-by-hand).

If the fix removes more than 5% of the events on purpose, add `--allow-shrink` to
`rebuild`.

## Accept a real drop of rows

The ingest refused a refresh with an error such as `eodi: 380 events, 431 before`. The
refused files are in the raw store.

1. Check on the site of the source that the rows are really gone. An outage of the source
   is more likely than a correction, and it ends without you.
2. Run `TRACKER_STORE=hf uv run tracker rebuild <name> --allow-shrink`.
3. [Run the data run by hand](maintainer.md#run-the-data-run-by-hand). The error leaves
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
3. On a local store, compare the new clean table with the old one.
4. Write the new version in the docstring, in the credit of `README.md` and in
   [In the data](sources.md#in-the-data). If the years or the address of the dataset
   change, also correct them in the registry and in the source table of `README.md`.
5. After the merge, run `TRACKER_STORE=hf uv run tracker ingest <name>`, because the data
   run downloads a static source only once. Then
   [run the data run by hand](maintainer.md#run-the-data-run-by-hand).

## Refresh the town names

GeoNames changes each day, but the data run downloads it only once. Run
`TRACKER_STORE=hf uv run tracker ingest geonames`: the next build reads the new file.

## Take newer threat groups

The names of the threat groups come from one commit of the
[MISP galaxy](https://github.com/MISP/misp-galaxy/commits/main/clusters/threat-actor.json).

1. Set `COMMIT` in `src/tracker/reference/actors.py`.
2. Set `SHA256` to the digest of the file at this commit:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/MISP/misp-galaxy/<commit>/clusters/threat-actor.json | sha256sum
   ```

3. On a local store, run `uv run tracker ingest misp_galaxy`, then `uv run tracker build`.
   Compare the new `threat_actors` table with the published one.
4. After the merge, run `TRACKER_STORE=hf uv run tracker ingest misp_galaxy`, then
   [the data run](maintainer.md#run-the-data-run-by-hand).

## Fetch the older days of Stanford

The data run adds only the days after the stored ones. The job Stanford history gets the
days before them, back to 1 January 2022.

1. Run `gh workflow run data.yml -f history=true`. The job starts after the job Data.
2. If the job stops before the end, for example at its limit of 60 minutes, run it again.
   It goes on from the oldest stored day.
3. Wait for the next data run, which publishes the days.

## Correct the data by hand

Some corrections are in a file of `curation/`, not in the code. Change them in a pull
request that gives the reason:

| File | What a line does | Takes effect at |
| --- | --- | --- |
| `merges.csv` | Joins two events that record one incident, with the reason | the next build |
| `splits.csv` | Separates two events that the match rule joins, with the reason | the next build |
| `actors.csv` | Gives the country of a threat group that the MISP galaxy leaves without one, with the page and its exact words | the next build |
| `cedb_title_actors.csv` | Lets the description of the Cyber Events Database be the title of the events of one actor. A value that can name a person [stays out](autoapi/tracker/sources/cedb/index.rst) | the next ingest of `cedb` |

The build stops when a line of `merges.csv` or `splits.csv` names an event that the data
no longer has. Correct or remove that line.
