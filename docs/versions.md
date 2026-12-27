# Change the schema or release

Change the form of the published data, or publish a version of the project. The data and
the code have separate version numbers: `SCHEMA_VERSION` in `src/tracker/schema.py`, and
`version` in `pyproject.toml`. A new data version does not change the code version.

## Change the schema

A major version needs a [decision record](maintainer.md#record-a-decision) first. For a
new source or a mapping fix, follow [Add or change a source](add-a-source.md), then
[raise the data version](#raise-the-data-version).

### Change a column or an allowed value

1. Change `src/tracker/schema.py`. Write one comment on the line of each column, because
   the data dictionary shows it. Keep the lists and the constants in the form that they
   have: `docs/conf.py` reads them without importing the file, and the docs build fails on
   a form that it cannot read. A column can also go in other lists of the file:
   - `NUMERIC_COLUMNS`, for a number. Without it, the build publishes the column as text,
     and no test fails.
   - `ALLOWED_VALUES`, for a fixed list of values.
   - `REQUIRED`, for a column that is never empty.

   A new category also needs its domain in `CATEGORY_DOMAINS`.
2. Fill a new column in each event adapter of `src/tracker/sources/`, with `None` when the
   source has no such field.
3. In `src/tracker/display/labels.py`, give a new column its name in `FIELD_LABELS`. Give a
   new value its label, and its meaning when its list has one. A new domain also needs
   [a colour](add-a-source.md#register-the-source). Then
   [translate the texts](app.md#change-a-text).
4. In `prepare_events` of `src/tracker/display/views.py`, add a new or renamed column,
   empty, when the data does not have it. Without this, the CSV download fails on the data
   of an older version, and so does each page that reads the column.
5. For a renamed or removed column, find its readers with `git grep <old name>`. For any
   change to `event_status`, `drone_presence` or `attribution`, a new value included, also
   correct [Reading the data](data-dictionary.md#reading-the-data).
6. Update the sample events in `tests/fixtures/events/`. They have the columns of
   `COLUMNS`, in the same order.
7. Compare the data before and after your change, on a
   [local store](add-a-source.md#how-a-source-runs) that you filled with the code of `main`:
   - with the code of `main`, run `uv run tracker build --out /tmp/before`;
   - with your code, run `uv run tracker rebuild`, then
     `uv run tracker build --out /tmp/after`. If the change drops rows on purpose, add
     `--allow-shrink` to the rebuild.

   The rebuild reads the stored files, so each difference between the two folders comes from
   your change.
8. [Raise the data version](#raise-the-data-version), then [run the checks](checks.md).
9. Right after the merge, pull `main` and run `TRACKER_STORE=hf uv run tracker rebuild`,
   with `--allow-shrink` if step 7 needed it. Then start
   [the data run](operations.md#run-the-data-run-by-hand). The data run refreshes the live
   sources only, so without the rebuild a static source keeps its old columns and values.
   Until the data run ends, the new app reads the data of the old version.

### Raise the data version

1. Raise `SCHEMA_VERSION` in `src/tracker/schema.py` by the rule of
   [record 0007](decisions/0007-changelog.md). A daily refresh changes no version.
   - Major: a column, table, file or value is removed or renamed.
   - Minor: any other change of form, a new source included.
   - Patch: a fix of values that the project's processing produced wrongly, with the same
     columns, tables, types and allowed values.
2. Add a section for the version at the top of the list in `cards/versions-open.md` and in
   `cards/versions-nc.md`, in the form of the sections below it. Say what changed, and how
   to go from the old version to the new one. When the version changes nothing in one of
   the two datasets, say that there.
3. Write the trailer `Data-Version` in the last paragraph of the commit that raises
   `SCHEMA_VERSION`, with the other footers: the `Changelog` check of the pull request reads
   it there. Write it also in the last paragraph of the squash commit message. It becomes
   the entry of the changelog, in the imperative mood:

   ```text
   Data-Version: 2.7.0 add the table gnss_interference (NonCommercial dataset only)
   ```

   When the pull request has two or more commits, GitHub lists them in the message that it
   proposes: move the trailer to the last paragraph.
4. After the next publish, read the run summary. It says that the tag `v<version>` was
   created on each dataset, or it asks you to
   [create the tag by hand](#create-a-tag-by-hand).

### Create a tag by hand

The token of the run may not have the right to create a tag. Sign in with
`uv run hf auth login`, and take the version and the commit of each dataset from the run
summary. A tag is never moved, so check the commit before you run:

```bash
uv run hf repos tag create sam-bot/europe-hybrid-incidents v<version> --repo-type dataset --revision <commit>
uv run hf repos tag create sam-bot/europe-hybrid-incidents-nc v<version> --repo-type dataset --revision <commit>
```

## Release

Release at the end of each milestone, when its last issue closes. The release covers each
change merged since the last one, from any milestone. Until 1.0.0, raise the minor version
(0.2.0, 0.3.0).

`CHANGELOG.md` changes only in the pull request of a release.
[Record 0007](decisions/0007-changelog.md) gives its form.

1. In one pull request, set `version` in `pyproject.toml` and run `uv lock`. The version is
   written there only: `tracker.__version__` reads the metadata of the package.
2. Add the draft of the release at the top of `CHANGELOG.md`. The command needs the full
   history and the tags:

   ```bash
   uv run git-cliff --unreleased --tag vX.Y.Z --prepend CHANGELOG.md
   ```

3. Edit the draft, and keep one commit link at the end of each entry:
   - remove an entry that no reader needs, such as a `build` commit that changes only
     development dependencies;
   - rephrase an unclear entry, merge related ones, and remove changes that cancel each
     other;
   - move an entry whose category is wrong, such as a `feat` that changes an existing
     behaviour;
   - add a change that users see and that the draft
     [leaves out](#what-the-draft-leaves-out).
4. Commit `pyproject.toml`, `uv.lock` and `CHANGELOG.md`, with the commit that sets the
   version last. Then run `uv run python scripts/check_changelog.py`. The check reads the
   version from the commits, so it sees the new one only after this commit.
5. Squash-merge the pull request, then pull `main`.
6. Tag the squash commit: `git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`.
7. Copy the section of the release to a file, and add under it the facts that are not
   changes, if any. Then run
   `gh release create vX.Y.Z --verify-tag --notes-file <file>`.
8. Check that the release page shows the notes.

### What the draft leaves out

The draft reads the commits of `main`. To see the changes that wait for a release, run
`uv run git-cliff --unreleased`.

It leaves out the types `docs`, `ci`, `test`, `style` and `chore`. If such a commit breaks
a reader, mark it as breaking (`!`) when you merge it, so that the draft holds it.

If a commit of `main` lacks its `Data-Version` trailer, add a `commit_preprocessors` line
for it to `cliff.toml`. The history of `main` is never rewritten.
