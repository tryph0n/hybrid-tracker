# 0007. Changelog in the Common Changelog form, drafted at each release

Status: Accepted.
Date: 2026-11-30.

## Context

Since `v0.1.0`, `SCHEMA_VERSION` took eight values (2.0.0 to 2.7.0). The
hand-written `[Unreleased]` section of `CHANGELOG.md` named only five of them,
in three forms, and no entry named 2.1.0, 2.4.0 or 2.5.0. A changelog that
names some of the changes is as dangerous as no changelog
([Keep a Changelog, "Inconsistent Changes"](https://keepachangelog.com/en/1.1.0/#inconsistent-changes)).
Record 0003 says that the changelog, version and first tag ticket keeps the code
changelog by hand.

Facts that the decision depends on:

- The project has one maintainer, and each change reaches `main` as one squash
  commit with a Conventional Commits title.
- The dataset tags `v<version>` are on the Hugging Face Hub, not in git, so a
  tool that reads the git history finds the data versions only in the commits.
- `main` refuses a force push, so the history is never rewritten.
- Common Changelog says that a changelog written only by a tool is poor, and
  that a file written after each merge needs one more commit for each merge
  ([Common Changelog, 6.1](https://common-changelog.org/#61-why-spend-time-on-a-changelog) and [6.2](https://common-changelog.org/#62-how-is-this-different-from-keep-a-changelog)).

## Decision

We write `CHANGELOG.md` in the [Common Changelog](https://common-changelog.org/)
form, and we draft each release with git-cliff from the merged commits, then
edit the draft by hand.

Form of the file (`cliff.toml` writes it):

- The file has the heading `# Changelog` and then only releases. It has no
  `[Unreleased]` section.
- A release heading is `## [X.Y.Z] - YYYY-MM-DD`. The version links to its
  GitHub release, and the notes of that release are the same text as the section.
- The categories come in this order: Changed, Added, Removed, Fixed. In a
  category, the breaking changes come first, then the data entries, then the
  other changes, each group with the newest first.
- A breaking change of any commit type has the prefix `**Breaking:** `.
- An entry is the description of the commit in the imperative mood, with no
  type, scope or pull request number, and ends with one link to its commit.
- A data entry has the prefix `**Data X.Y.Z:**`, which links to the section of
  that version in a dataset card. It comes from the trailer
  `Data-Version: <version> <change>` in the last paragraph of the squash commit
  message. A major data version also gets the prefix `**Breaking:**`.

> The page "Change the schema or release" gives the current steps: how to
> [release](../versions.md#release) and how to
> [raise the data version](../versions.md#raise-the-data-version).

Release steps:

- The file changes only in the release pull request. The maintainer sets the
  version in `pyproject.toml`, runs `uv lock`, adds the git-cliff draft at the
  top of the file, edits it by hand, and commits.
- After the squash merge, the maintainer tags the commit and publishes the
  section as the notes of the GitHub release.
- A project release comes at the end of each milestone, and covers each change
  merged since the last release. Until 1.0.0, each release raises the minor
  version. The code version and the data version stay two separate lines.

When the data version changes:

- Major: a column, table, file or value is removed or renamed.
- Minor: any other change of form, a new source included.
- Patch: a fix of values that the processing of the project produced wrongly,
  with the same columns, tables, types and allowed values.
- A daily refresh changes no version.

The Changelog job of the pipeline fails when a value of `SCHEMA_VERSION` has no
data entry in the draft or in the file, or when an entry has no commit link.

## Alternatives rejected

- A file written by a CI job after each merge: it adds one commit for each
  merge, and the bot commits of the daily run were removed for the same reason
  (record 0003).
- GitHub generated release notes: they are not a file of the repository, and
  they group by pull request labels that the pull requests do not carry.
- A tool that calls the GitHub API for pull request links: the draft would need
  a token and a network, and would change with the state of the remote.
- Keep a Changelog with a hand-written `[Unreleased]` section: it leaves the
  order of the categories, the references and the mark of a breaking change
  open, and it let three data versions go unnamed.

## Consequences

- Each squash commit that changes `SCHEMA_VERSION` needs the trailer. The
  Changelog job reports a missing one.
- A trailer forgotten on `main` is fixed by a `commit_preprocessors` line in
  `cliff.toml` for that commit, because the history is not rewritten.
- A change with a hidden commit type (`docs`, `ci`, `test`, `style`, `chore`)
  does not show in the draft unless it is breaking. The maintainer adds such an
  entry by hand when users see the change.
- Record 0003 keeps its other rules. This record replaces its sentence that the
  code changelog is kept by hand. Record 0002 keeps its status: the data
  version rules above add to its versioning rule.
- Review this record when the project has more than one maintainer.
