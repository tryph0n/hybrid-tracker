## Versions

The dataset follows [semantic versioning](https://semver.org/spec/v2.0.0.html).
A removed or renamed column is a major version. Each version has a tag on the
Hugging Face dataset, `v<version>`, on the commit of its first upload. A tag is
never moved, and two tags are not on the first upload of their version:

- `v1.0.0` is on the last upload of 1.0.0, the commit
  [964dc30](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents/commit/964dc307ce734b75f9d8dd6661c27563e8404d70)
  of 25 November 2026, the last one before `v2.0.0`. The files of 1.0.0 were on
  the dataset since 23 November.
- `v2.4.0` is on the second upload of 2.4.0,
  [b5700de](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents/commit/b5700de5f86aee790ca7447401317c1ccc0e0f17)
  (27 November, 21:13 UTC). The first upload is
  [e81ad1c](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents/commit/e81ad1cad25e75d6e7826c3e9228a89f1cd9c7d5)
  (13:59 UTC).

The files changed with the first upload of the published tables. Until then, the
dataset held one CSV file per source (`eodi.csv`, `leiden.csv`). The tags
`v1.0.0`, `v2.0.0` and `v2.1.0` hold these files and have no `events.parquet`.
The branch `main` holds `events.parquet` and `events.csv`, and no longer holds
`eodi.csv` or `leiden.csv`. The other tables are the ones that the top of this
card lists. To read a tag, use the file names of that tag.

### 2.14.0

A new allowed value of `category`: `undetermined_cyber_event`, in the domain
`cyber`. This dataset holds no row with it, because it has no CEDB and no
EuRepoC rows. The NonCommercial dataset now joins several CEDB rows in one incident;
the clusters of this dataset do not change. Its tables and columns do not change.
The tag `v2.14.0` is on the commit of the first upload.

### 2.13.1

A fix of wrong values. An EODI event that the source places only in a region,
such as the county of Tulcea in Romania, now has `geo_precision` `region`, and
its `lat` and `lon` are empty. Before, it had `place` and, when a town had the
name of the region, the coordinates of that town (20 events on 27 December
2026). They are the first rows of this dataset with the value `region`. If you
select the rows with `geo_precision` `place`, add `region` to keep these events.
The columns, the tables and the allowed values do not change. The tag `v2.13.1`
is on the commit of the first upload.

### 2.13.0

The same tables and columns as 2.12.0. The version follows the NonCommercial
dataset, which gets the table `gnss_layer` that this dataset does not hold. The
tag `v2.13.0` is on the commit of the first upload.

### 2.12.0

An empty cell of `end_date`, `countries`, `place`, `subcategory`, `actors` and
`attributed_by` has one form: null in `events.parquet`, and an empty field in
`events.csv`. Before, the rows of some sources held an empty text there (`""` in
the CSV file) and the rows of EODI held null. The two forms meant the same, so
no value is lost. The columns, the tables and the allowed values do not change.
The tag `v2.12.0` is on the commit of the first upload.

### 2.11.0

The same tables and columns as 2.10.0. The version follows the NonCommercial
dataset, which gets the table `threat_actors` that this dataset already has. The
tag `v2.11.0` is on the commit of the first upload.

### 2.10.0

A new context table, `disinformation_cases`, from EUvsDisinfo (a project of the
East StratCom Task Force of the EEAS, reuse authorised with acknowledgement of
the source): one row per case of disinformation that it records, dated from
1 January 2022, in month files. It is not a list of events: no row of `events`
comes from it. The `sources` table has a row for the source. No column and no
value of a column of the other tables changes. The tag `v2.10.0` is on the
commit of the first upload.

### 2.9.0

The same tables and columns as 2.8.0. The version follows the NonCommercial dataset, which has
a new source, `cedb`. No row of this dataset comes from it. The tag `v2.9.0` is
on the commit of the first upload.

### 2.8.0

The same tables and columns as 2.7.0. The version follows the NonCommercial dataset, which has
a new value `region` of `geo_precision`. No row of this dataset has the value
`region`. The tag `v2.8.0` is on the commit of the first upload.

### 2.7.0

The same tables and columns as 2.6.0. The version follows the NonCommercial dataset, which has
a new table (`gnss_interference`) that this dataset does not hold. The tag
`v2.7.0` is on the commit of the first upload.

### 2.6.0

One new column in `events`: `drone_presence`. It gives whether an authority
attributes the incident to a drone: `confirmed`, `not_confirmed`,
`not_substantiated` or `ruled_out`, the four words of the EODI field
`presencia_dron`. It is empty for a source that has no such field (Leiden). The
files of the versions before this one have no column `drone_presence`. The
values of `event_status` of the
EODI rows change: they now come from the EODI field `estado` (confirmed and
attributed give `confirmed`, reported gives `unconfirmed`), no longer from the
drone presence. An incident with a ruled-out drone is no longer `dismissed`. It
changes no column of `sources`, `quality` or `threat_actors`. The tag `v2.6.0`
is on the commit of the first upload.

### 2.5.0

One new column in the `quality` table: `cause`. It gives why a source needs
attention in that run: no clean table, a refresh that failed after a download,
no row in its clean table, or, for a live source, no successful fetch for more
than three days. Several causes are joined with `; `. It is blank when the
source has no cause, and in the rows of the runs before this version. A source
with no clean table is left out of the other tables, and keeps a row in
`quality` with zero rows and this cause. It changes no column of `events`,
`sources` or `threat_actors`. The tag `v2.5.0` is on the commit of the first
upload.

### 2.4.0

Two new columns in the `quality` table: `downloaded_at` and
`updated_by_source`. `downloaded_at` is the time of the newest download that
the mapping, the validation and the shrink guard accepted, so it gives the age
of the data in the dataset. `last_fetch_at` keeps its meaning: the last download
that reached the source, also when its file was then rejected.
`updated_by_source` is the date of the last change that the source gives, and it
is blank when the source gives none. Both are blank in the rows of the runs
before this version. It changes no column of `events`, `sources` or
`threat_actors`. The tag `v2.4.0` is on the commit of the second upload.

### 2.3.0

New table `threat_actors`: one row per threat group, with its aliases, its
country of origin and the suspected state sponsor when the MISP galaxy gives
one. For a curated country, the columns `country_url`, `country_publisher`,
`country_quote`, `stance_url`, `stance_publisher` and `stance_quote` give the
sources and their exact words; they are empty for a country of the MISP
galaxy. It changes no column of `events` or `sources`. The tag `v2.3.0` is on the
commit of the first upload.

### 2.2.0

Three new columns: `cluster_id`, `n_sources` and `is_canonical`. A
cluster is the rows of different sources that record one incident (record 0004
of the project). Count incidents with `is_canonical`: it is true on one row of
each cluster. The other fields can differ between the rows of a cluster: count
by domain with the distinct `cluster_id` of each `domain`, not only the
canonical rows, because one incident can have a different domain in each
source. `cluster_id` can differ from the one of the other dataset for one
incident. The older versions have no cluster columns, and each row is one
incident. The tag `v2.2.0` is on the commit of the first upload.

### 2.1.0

New value `year` for `date_precision`: a date known to the year only, stored on
1 January. No column changes. Leiden events whose month is "Unknown" in the
source (one event, `leiden:631573191ba1`) now have `year` instead of `month`;
every other Leiden row keeps `month`.

### 2.0.0

Schema v2 (record 0002 of the project). 20 columns: `domain`, `actors`,
`attribution` and `attributed_by` replace `russia_link`, and `countries`
(several codes), `end_date`, `geo_precision` and others are new.
Mapping from 1.0.0:

| Source | 1.0.0 | 2.0.0 |
| --- | --- | --- |
| EODI | `drone_overflight`, `airport_disruption`, `airspace_incursion` | `domain` `air`, same `category` |
| EODI | `russia_link` `official` | `actors` `RU`, `attribution` `official`, `attributed_by` from the register |
| EODI | `russia_link` `none` | `actors` empty, `attribution` `none` (a state that the register names keeps its code) |
| Leiden | `influence` | `information`: `influence_operation`, `symbolic_vandalism` |
| Leiden | `reconnaissance` | `espionage` / `reconnaissance` |
| Leiden | `sabotage_attack`: Sabotage, Arson | `sabotage`: `sabotage`, `arson` |
| Leiden | `sabotage_attack`: Terrorism, Assassination | `violence`: `bomb_or_threat`, `assassination` |
| Leiden | `other`: Disruption, Disruptive immigration, Unknown | `air` / `airspace_disruption`; `other` / `instrumentalised_migration`, `unclassified` |
| Leiden | `russia_link` `assessed` | `actors` `RU`, `attribution` `assessed` |

### 1.0.0

The first schema, with the column `russia_link` (`official`, `assessed`,
`none`). Tag: `v1.0.0`.

To read this version, give the tag in the path. The `storage_options`
argument `revision` is ignored, so do not use it.

```python
import pandas as pd

old = pd.read_csv("hf://datasets/sam-bot/europe-hybrid-incidents@v1.0.0/eodi.csv")
```
