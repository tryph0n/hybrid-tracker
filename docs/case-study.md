# Case study: a daily record of hybrid incidents in Europe

Once a day, this project builds one table from what four curated datasets record
about drone incidents, sabotage, cyber incidents and other events in Europe since
2022. It publishes the table as two public datasets, and shows it on a
[front page](https://tryph0n.github.io/hybrid-tracker/) and a dashboard.

The hardest choice was to leave the news out, although no open dataset holds most new
events ([record 0006](decisions/0006-news.md)). A person has to read each news item
before it becomes a row, because a wrong attribution can harm someone. That makes a
queue to clear every day, and I cannot give it the time
([record 0008](decisions/0008-no-news-pipeline.md)).

The cost is coverage. In the
[data of 26 December 2026](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc/tree/e86fc1c6bd12b6cbe82fdd6ce92eb0669d59bca2),
every event of 2026 comes from one drone dataset or one cyber dataset. The newest
sabotage is from December 2025, the last month of the snapshot that records sabotage.

## The problem

Each dataset has its own columns, licence and rhythm, from a daily refresh to a
snapshot that never changes ([sources](index.md#data)). Two of them can record the
same incident, which should count once ([record 0004](decisions/0004-deduplication.md)).

When a source links an incident to a state, the table says who made that statement and
adds no conclusion of its own ([record 0002](decisions/0002-schema-v2.md)).

The [data path figure](high-level-design.md) shows the way from a source to a reader.

## Trade-offs

These four choices gave something up. The high-level design lists the
[main decisions](high-level-design.md#main-decisions), and the start page gives the
stack and [how I work with AI agents](index.md#how-it-is-built).

### Files, not a database server

The data sits in Parquet files on the Hugging Face Hub, and the daily run builds the
table of events with DuckDB inside its own process. For about two thousand events, a
database server would be one more service to run
([ticket #43](https://github.com/tryph0n/hybrid-tracker/issues/43)).

What I gave up is the freedom to rewrite a table at no cost, because the Hub keeps
every version of a file. The table of GNSS (satellite navigation) interference is one
file per month: rewritten whole each day, it would add 24 to 27 GB a year
([record 0003](decisions/0003-storage.md)).

### Streamlit, behind a static front page

Streamlit gives the dashboard ready-made filters, tables and controls. On a static
site, I would have to build them.

The cost is a wait: the free host stops the dashboard after 15 minutes without a
visit, and a restart takes about one minute. So the link to share is a static front
page, which opens at once and wakes the dashboard while you read. That shortens the
wait but does not remove it ([record 0005](decisions/0005-pages-and-design.md)).

### No API of my own

The two public datasets, split by licence ([record 0003](decisions/0003-storage.md)),
are the API: Parquet files, version tags and the Hub's JSON service.

That JSON service is not mine to repair. On 27 December 2026, its filter and its
search gave no answer for minutes at a time. The Parquet files still downloaded
([record 0009](decisions/0009-api.md)).

### Free hosting

The dashboard, the front page, the data and these docs are on free plans.

The dashboard has only a tenth of a processor and 512 MB of memory
([Render plans](https://render.com/docs/compute-plans)). A second free service would share the same
750 hours and 5 GB of traffic a month, and Render can suspend both when one of these
runs out ([record 0009](decisions/0009-api.md#if-the-decision-is-reopened)).

## Figures

Read on 27 December 2026.

| Figure | Value | Where to check it |
| --- | --- | --- |
| Incidents | 1,915 in the data of 26 December 2026. Some cyber incidents count [more than once](#what-i-would-do-next). | [Front page](https://tryph0n.github.io/hybrid-tracker/), rebuilt by each daily run |
| Sources | 6: four give events, two give context | [Data](index.md#data) |
| Time of a daily run | About 5 minutes (3 to 10): the median of 13 scheduled runs (04:17 UTC), 13 to 26 December 2026. The run of 17 December is left out: it was cancelled, then started again by hand. | [Data runs](https://github.com/tryph0n/hybrid-tracker/actions/workflows/data.yml) |
| Monthly cost of Render, GitHub, Hugging Face and Read the Docs | 0 USD, on their free plans | [Render](https://render.com/pricing), [GitHub](https://docs.github.com/en/billing/concepts/product-billing/github-actions), [Hugging Face](https://huggingface.co/docs/hub/storage-limits), [Read the Docs](https://about.readthedocs.com/pricing/) |

The cost row leaves out the image registry, the scheduler that starts the daily run
and the monitor that warns me when a run is missing.

## What I would do next

- Add a source, to cover more than drones and cyber incidents after 2025. Some
  [permission requests](permissions.md) still wait for an answer
  ([#97](https://github.com/tryph0n/hybrid-tracker/issues/97)).
- Count each cyber incident once. On 14 December 2026, about 62 to 69 of the 1,821
  incidents were a second or third record of another one
  ([#552](https://github.com/tryph0n/hybrid-tracker/issues/552)).
- Explain in the dashboard how the data is made, and add the limits of the method
  ([#203](https://github.com/tryph0n/hybrid-tracker/issues/203)).
- Release version 1.0.0, so that a reader can cite one version of the code and the
  data that goes with it ([#87](https://github.com/tryph0n/hybrid-tracker/issues/87)).
