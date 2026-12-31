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
- [Change the schema or release](versions.md): a column or an allowed value, the data
  version and its tags, the changelog and the release of the project.
- [Operations](operations.md): the runbook of an alert or a red run, the data run by
  hand, the roll back, the credentials, the settings and the security rules.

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
- When a change makes a [diagram](diagrams.md) false, correct it in the same pull request,
  or open an issue.

## Record a decision

A new service, a new storage layer, a new framework or a major version of the schema
needs a decision record. See [how to add one](decisions/index.md#add-a-record).
