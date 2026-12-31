# Diagrams

This page shows every diagram of the project. Each one is explained on its own page.
When you change a file that this page names, read the diagram again.

## Data path

How does the data get from the sources to the readers? Also on the
[home page](index.md) and in the [high-level design](high-level-design.md).

```{include} high-level-design.md
:start-after: <!-- data path: start -->
:end-before: <!-- data path: end -->
```

What makes it false:

- the run, the dashboard or the front page moves to another host:
  `.github/workflows/data.yml`, `.github/workflows/deploy.yml`,
  `.github/workflows/pages.yml`;
- ingest writes something else to the raw store, or build reads something else from it:
  `src/tracker/pipeline/ingest.py`, `src/tracker/pipeline/build.py`;
- a dataset holds other rows: `sql/03_family.sql`;
- the dashboard or the front page reads another dataset: `src/tracker/display/hub.py`.

A test checks only that the README has the same diagram. Read the rest yourself.

## Daily run

What does the daily run do with the data? Also in
[Runs](high-level-design.md#runs).

```{include} high-level-design.md
:start-after: <!-- daily run: start -->
:end-before: <!-- daily run: end -->
```

What makes it false:

- a job is added, removed or moved, or the order of the commands changes:
  `.github/workflows/data.yml`;
- a step does something else, or in another order: `src/tracker/pipeline/ingest.py`,
  `src/tracker/pipeline/build.py`, `sql/02_geocode.sql`, `sql/03_family.sql`,
  `src/tracker/pipeline/quality.py`;
- `curation/` gets a new file, or another step reads one of its files.

A test checks only that `data.yml` has each job of the diagram. Read the rest yourself.

## Layers of the code

In which order do the layers build on each other? Also in
[Layers](architecture.md#layers).

```{include} architecture.md
:start-after: <!-- layers: start -->
:end-before: <!-- layers: end -->
```

What makes it false: a new layer, or a change of the imports that a layer may have, in
`tests/test_layers.py`.

A test checks the layers and the arrows. Read only the second line of each box yourself.
