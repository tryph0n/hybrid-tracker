# Case study: a daily record of hybrid incidents in Europe

Once a day, this project builds one table from what four curated datasets record
about drone incidents, sabotage, cyber incidents and other events in Europe since
2022. It publishes the table for download, and shows it on a
[front page](https://tryph0n.github.io/hybrid-tracker/) and a dashboard.

The hardest choice was to leave the news out. A person has to read each news item
before it becomes a row, because a wrong attribution can harm someone. That makes a
queue to clear every day, and I cannot give it the time. So I dropped the news
pipeline that I had planned ([record 0008](decisions/0008-no-news-pipeline.md)).

The price is cover: the table knows only what its sources know. In the
[data of 26 December 2026](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc),
every event of 2026 is a drone incident or a cyber incident. The newest sabotage is
from December 2025, the last month of the snapshot that records it.

## The problem

The records exist, but they do not fit together. Each dataset has its own columns,
its own licence and its own rhythm, from a daily refresh to a snapshot that never
changes ([sources](index.md#data)). Two of them can also record the same incident,
which must count once ([record 0004](decisions/0004-deduplication.md)).

The delicate part is who did it. When a source names a state, the table says who made
that statement, and adds no conclusion of its own
([record 0002](decisions/0002-schema-v2.md)).

The [data path figure](high-level-design.md) shows how a record gets from a source to
a reader.

## Trade-offs

Each of these four choices gave something up. The high-level design lists the
[main decisions](high-level-design.md#main-decisions), and the start page gives the
stack and [how I work with AI agents](index.md#how-it-is-built).

### Files, not a database server

The data sits in Parquet files on the Hugging Face Hub, and the daily run builds the
table of events with DuckDB inside its own process. A database server would be one
more service to run, for about two thousand events
([ticket #43](https://github.com/tryph0n/hybrid-tracker/issues/43)).

What I gave up is the freedom to rewrite a table at no cost, because the Hub keeps
every version of a file. The table of GPS interference is one file per month for that
reason: rewritten whole each day, it would add 24 to 27 GB a year
([record 0003](decisions/0003-storage.md)).

### Streamlit, behind a static front page

Streamlit gives the dashboard its filters, tables and chart controls, which a static
site would need written by hand.

What I gave up is a dashboard that opens at once. The free host stops it after
15 minutes without a visit, and a restart takes about one minute. So a static front
page opens first and wakes the dashboard while you read. That shortens the wait and
does not remove it ([record 0005](decisions/0005-pages-and-design.md)).

### No API of my own

The public datasets are the API: Parquet files, version tags and the JSON service of
the Hub.

What I gave up is control of that JSON service. On 27 December 2026, its filter and
its search gave no answer for minutes at a time, and nothing in the project could
repair it. The files still downloaded ([record 0009](decisions/0009-api.md)).

### Free hosting

The dashboard, the front page, the data and these docs are on free plans.

What I gave up is speed and certainty. The dashboard has a tenth of a processor and
512 MB of memory ([settings](maintainer.md#settings)). There is no room for a second
free service either. The two would share 750 hours and 5 GB of traffic a month, and
Render can suspend both when one of these runs out
([record 0009](decisions/0009-api.md#if-the-decision-is-reopened)).

## Figures

I read these figures on 27 December 2026. The last column says where to read each one
again.

| Figure | Value | Read it again |
| --- | --- | --- |
| Events, each incident counted once | 1,915 | [Front page](https://tryph0n.github.io/hybrid-tracker/), rebuilt by each daily run |
| Sources | 6: four give events, two give context | [Data](index.md#data) |
| Time of a daily run | 5 min 44 s, the median of the 14 scheduled runs from 13 to 26 December | [Data runs](https://github.com/tryph0n/hybrid-tracker/actions/workflows/data.yml) |
| Monthly cost of these four hosts: Render, GitHub, Hugging Face, Read the Docs | 0 USD, on their free plans | Prices of [Render](https://render.com/pricing), [GitHub](https://docs.github.com/en/billing/concepts/product-billing/github-actions), [Hugging Face](https://huggingface.co/pricing) and [Read the Docs](https://about.readthedocs.com/pricing/) |

## What I would do next

- Add a source, to win back some of the cover that the news would give. Five of the
  [permission requests](permissions.md) of 2 December 2026 still wait for an answer
  ([#97](https://github.com/tryph0n/hybrid-tracker/issues/97)).
- Count each cyber incident once. On 14 December 2026, about 62 to 69 of the 1,821
  published incidents were a second or third record of another one
  ([#552](https://github.com/tryph0n/hybrid-tracker/issues/552)).
- Explain in the dashboard how the data is made and what it cannot show
  ([#203](https://github.com/tryph0n/hybrid-tracker/issues/203)).
- Release version 1.0.0, so that a reader can pin the code and the data together
  ([#87](https://github.com/tryph0n/hybrid-tracker/issues/87)).
