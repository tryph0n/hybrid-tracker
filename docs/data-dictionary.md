# Data dictionary

Schema version: {{ schema_version }}.

## Reading the data

A reported incident is not a confirmed one, and a confirmed one is not an
attribution. Four fields keep these questions apart:

- `event_status`: is the event itself established (`confirmed`, `unconfirmed`,
  `dismissed`)? For EODI it comes from the field `estado`.
- `drone_presence`: does an authority attribute the incident to a drone
  (`confirmed`, `not_confirmed`, `not_substantiated`, `ruled_out`)? It is a fact
  apart from `event_status`, and it is empty for a source with no such field.
- `actors`: which states a source links to the event (ISO codes joined by ";").
  It is empty when nobody attributes the event.
- `attribution`: how strong that link is (`official` authority, `assessed` by
  the source's analysts, `claimed` by a group, `none`). `attributed_by` names
  who made the link.

`domain` groups the events (air, sabotage, violence, maritime, cyber,
information, espionage, other), and `category` refines it.

The data has a version, {{ schema_version }} today. The first version (1.0.0) used other
column names. It stays readable at the tag `v1.0.0` of the dataset, for example
`pd.read_csv("hf://datasets/sam-bot/europe-hybrid-incidents@v1.0.0/eodi.csv")`.
See the
[`Versions` section](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#versions)
of the dataset card for the mapping.

The dashboard hides `dismissed` events by default: add "Dismissed by the
source" to the Event status filter to show them. The Sources table counts all
stored events, whatever the filters.

Known limits: counts are de-duplicated across sources only, not inside one
source ([#147](https://github.com/tryph0n/hybrid-tracker/issues/147)), and
counts over time follow each source's coverage period (see the Sources table of the
dashboard). Some sources give a date to the month or year only (`date_precision` is
`month` or, since version 2.1.0, `year`) and the event is dated the 1st of the
month the source gives, or 1 January when the source gives the year only. The period filter places an
event by that date, so for a period other than "All time" an event of the
month that contains the period start can be left out, even if it took place
inside the period. The dashboard shows a note when this can apply.

## Columns

The table `events` and the clean tables that {py:func}`tracker.schema.validate`
checks have these columns, in this order. The other tables have their own
columns. This table is built from `src/tracker/schema.py` at each docs build,
so it follows the code.

{{ columns_table }}

An empty cell of `end_date`, `countries`, `place`, `subcategory`, `actors` and
`attributed_by` is null in the Parquet file and an empty field in the CSV file,
whatever the source. Before 2.12.0 the rows of CEDB, EuRepoC and Leiden held an
empty text there (`""` in the CSV file). The other columns keep their own
meaning for null: `actor_name` is null when no group matches, and
`drone_presence` is null when the source has no such field.

## Cluster columns

The two published tables have three more columns, after the ones above. The
clean tables that the adapters write do not have them: the build adds them
after it joins the rows of different sources that record one incident
(`docs/decisions/0004-deduplication.md`).

{{ cluster_columns_table }}
A cluster holds at most one row of each source. To count incidents, count the
rows where `is_canonical` is true, or the distinct `cluster_id`: the two
numbers are equal. A cluster has one canonical record, the row of the first
source in the source order. It gives the incident its id, and the app takes
the title, the dates and the place of a line from the first row of the cluster
in the source order.

The other fields can differ between the rows of one cluster: one source can
give another domain, status or attribution. The canonical record does not
decide them. The dashboard shows the value of each source on the line of the
incident, and counts an incident once in each domain that one of its rows
gives it, so the counts by domain can add up to more than the number of
incidents. To count by domain as the dashboard does, count the distinct
`cluster_id` for each `domain`, and not only the canonical rows.

`cluster_id` is the `event_id` of the canonical row. It groups the rows of one
version of the table: to keep a reference across versions, store an `event_id`
and look up its `cluster_id` in that version. It changes when a row of a source
higher in the order joins the cluster, when the canonical row leaves it, when
the `event_id` of the canonical row changes (a Leiden `event_id` is a hash of
the row text, made by the adapter), when the source order changes, and when a
curation line or a rule change moves rows. It can differ between the open dataset and the nc dataset for one
incident, because each dataset clusters its own rows: do not join the two
datasets on `cluster_id`. Counts are de-duplicated across sources only (see
[#147](https://github.com/tryph0n/hybrid-tracker/issues/147)).

## GNSS interference

The NonCommercial dataset has a context table, `gnss_interference` (added in
2.7.0), from Stanford GPS Lab (CC BY-NC 4.0). It has no event and no `event_id`:
it is not joined to `events`. It is stored as one file per month,
`gnss_interference/<YYYY>-<MM>.parquet`. One row is one H3 cell (resolution 4,
1,770 km2 on average) on one day, for the cells whose centre is in latitude {{ lat_range }}
and longitude {{ lon_range }}.

| Column | Meaning |
| --- | --- |
| `day` | The day of the daily file of the source (UTC). |
| `h3_index` | The H3 cell, as the source gives it. |
| `low_quality_count` | Aircraft whose ADS-B position messages report a Navigation Integrity Category below 7, a proxy for poor GNSS reception. |
| `total_aircraft_count` | All aircraft seen in the cell that day. |
| `low_quality_percent` | `low_quality_count` / `total_aircraft_count` x 100. The project computes it, the source does not give it. |

A daily count is the sum of the 24 hourly counts of the cell, so it counts
aircraft-hours, not distinct aircraft: an aircraft seen in a cell during 3 hours
counts 3 times. A cell with no aircraft has no row, so no row means no data, not
no interference. The table also leaves out each row of the source with 0
aircraft (both counts at 0): a source file can list such rows, for example on
31 October 2024, and they have no measure. The last {{ recheck_days }} days of the table may
still change: each run fetches these days again, stores a day again only when
the file of the source changed, and the table takes the newest stored file of
each day.

### The layer file

The NonCommercial dataset has a second table of the same source, `gnss_layer`
(added in 2.13.0), in one file, `gnss_layer.parquet`. It gives the share of each
cell over each period, with the two counts behind it, so that a reader does not
sum the month files. The file has no shape of the cell. One row
is one H3 cell over one period. The days of each period count back from the UTC
day of the run, and a day is in the period when it is after that day minus the
days of the period.

| Column | Meaning |
| --- | --- |
| `period` | The period: `all` (all time), `12m` (365 days), `90d` or `30d`. |
| `first_day` | The first day of the period that has a row in `gnss_interference`. |
| `last_day` | The last day of the period that has a row in `gnss_interference`. |
| `h3_index` | The H3 cell, as in `gnss_interference`. |
| `low_quality_percent` | The sum of `low_quality_count` over the days of the period divided by the sum of `total_aircraft_count` over the same days, times 100. It is not the mean of the daily percentages, which would give a day with 2 aircraft the weight of a day with 2,000. |
| `low_quality_count` | The sum of `low_quality_count` of `gnss_interference` over the days of the period (integer). |
| `total_aircraft_count` | The sum of `total_aircraft_count` of `gnss_interference` over the same days (integer). |
| `days_with_data` | The number of days of the period on which `gnss_interference` has a row for the cell (integer). A cell that the source records only on some days of the period has fewer days than the period. |

A cell with no row in the period has no row here: no row means no data, not no
interference. A period with no day of data has no row, so a run with no month
file writes the file with its columns and no row. The days of the period are
the days of the table, which is about 2 days behind: `last_day` is the newest
day that the table holds, not the day of the run.

## Disinformation cases

Both datasets have a context table, `disinformation_cases` (added in 2.10.0), from
EUvsDisinfo, a project of the East StratCom Task Force of the EEAS. The EEAS legal
notice allows reuse with acknowledgement of the source. It has no event and no
`event_id`: it is not joined to `events`. It is stored as one file per month,
`disinformation_cases/<YYYY>-<MM>.parquet`. One row is one case that EUvsDisinfo
records as disinformation: a published claim, not an incident. The table has no
point on the map. It holds the cases dated from {{ start_day }}.

| Column | Meaning |
| --- | --- |
| `case_id` | The identifier of the case at EUvsDisinfo, as text. |
| `day` | The date of the case, as EUvsDisinfo gives it. |
| `countries_discussed` | The countries that the claim is about, as alpha-2 codes (ISO 3166-1, plus `XK` for Kosovo) joined by `;`, not the place of an attack. A region (for example `EU` or `Europe`) or a former state (for example `USSR`) gives no code, so a case that names only these has an empty cell. |
| `title` | The headline of the case as EUvsDisinfo writes it. It sums up a claim that EUvsDisinfo records as disinformation, and it is not a statement of fact. |
| `url` | The page of the case on `euvsdisinfo.eu`. |

Each run reads the last {{ head_days }} days again, and a full read reads every case again every
{{ full_interval }}, so the rows may still change. A case that EUvsDisinfo removes stays in
the table, and a case dated before the last {{ head_days }} days that it edits keeps its
stored version, until the next complete full read: every {{ full_interval }}, longer
when a full read fails, which the alert shows. When EUvsDisinfo removes a case during a full read, the pages shift
and the full read can miss one other case; that case comes back at the next
complete full read.

## Threat actors

Both datasets have a second table, `threat_actors` (added in 2.3.0 to the open dataset and in 2.11.0 to the NonCommercial one; the rows are the same in both): one row
per threat group, from the MISP galaxy threat-actor cluster and the curation of
the project. It has no `event_id` and no join key with `events`: look a name up
with `tracker.reference.actors.Lookup`. The country is where the group is based; it is
not proof of state sponsorship, and the lookup never sets `attribution`.

| Column | Meaning |
| --- | --- |
| `actor` | Canonical name of the group. |
| `uuid` | UUID of the group in the MISP galaxy. Empty for a group added by the curation. |
| `aliases` | Other names of the group, as a list. |
| `country` | ISO 3166-1 alpha-2 code of the country where the group is based. Empty when no source gives it. |
| `state_sponsor` | ISO alpha-2 code of the suspected state sponsor that the MISP galaxy gives. Empty when it gives none. |
| `country_source` | Where `country` comes from: `misp-galaxy` or `curation`. |
| `country_url` | Curated countries only: the public page that says that the group is based in, or operates from, the country. |
| `country_publisher` | Curated countries only: the publisher of that page. |
| `country_quote` | Curated countries only: the exact words of that page that support the country. They give the strength of the source, for example "likely based in Russia". |
| `stance_url` | Curated countries only: a public page that calls the group pro-Russian. |
| `stance_publisher` | Curated countries only: the publisher of that page. |
| `stance_quote` | Curated countries only: the exact words of that page. |

The six columns from `country_url` to `stance_quote` are empty for a country that
comes from the MISP galaxy, and for a group with no country. The dataset card of each dataset
lists the curated countries with these words and links.
