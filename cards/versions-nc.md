## Versions

The dataset follows [semantic versioning](https://semver.org/spec/v2.0.0.html).
A removed or renamed column is a major version. Each version has a tag on the
Hugging Face dataset, `v<version>`, on the commit of its first upload. A tag is
never moved, and the tag `v2.4.0` is not on the first upload of its version: it
is on the second upload of 2.4.0,
[0ed5014](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc/commit/0ed5014b8075122d40ce9795a4d962c1f174a3a7)
(27 November, 21:13 UTC). The first upload is
[83a15a0](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc/commit/83a15a0b5fcd56263796524239abf92a84a7824c)
(13:59 UTC).

This dataset starts with schema 2.1.0. It has no earlier version.

### 2.14.0

A new allowed value of `category`: `undetermined_cyber_event`, in the domain
`cyber`, for a cyber row whose source gives no type: a CEDB row with the event
type `Undetermined`, and a EuRepoC incident whose only incident type is "Not
available". Before, the project left these rows out; 10 rows come in (9 CEDB and
1 EuRepoC, on 30 December 2026). If you select the cyber events by their
categories, add the new value to keep them. Nine more EuRepoC incidents come in:
five campaigns that start before 2022 and were still active in 2022, with the
start date of the source, or, for one of them, the start that its title gives,
and four incidents with no start date, dated the 1st of the month of their end
date, with the precision `month`. Twenty-four more cyber rows come in with a
place that a person of the project read in the source text: 22 CEDB rows and 2
EuRepoC incidents that name no target country. `place` holds the area or the
state, for example "Europe", and `countries` is empty, except for one row,
France. Two more CEDB rows come in because a CEDB target in Greenland now counts
in Denmark (`countries` `DK`, `place` "Greenland"). In the same way, a CEDB
target in Gibraltar, the Isle of Man or Guernsey counts in the United Kingdom.
`place` keeps the name of the source.

An incident can now hold several CEDB rows. Before, a cluster held at most one row
of each source. A person of the project joined, line by line, the rows that record
one cyber incident, so the number of incidents goes down: with the rows added in
this version, the data of 30 December 2026 gives 1,867 incidents, in place of the
1,969 that the same rows give without the joins. The joins lower the number, not
the sources. `n_sources` counts the sources, so it can be lower than the number of
rows with one `cluster_id`. The canonical row of an incident with CEDB rows only is
the earliest one. Each joined row takes the `cluster_id` of the canonical row of its
incident, so do not compare the `cluster_id` of these rows with an older version. To
count incidents, still count the rows where `is_canonical` is true.

The columns and the tables do not change. The tag `v2.14.0` is on the commit of the first upload.

### 2.13.1

A fix of wrong values. An EODI event that the source places only in a region,
such as the county of Tulcea in Romania, now has `geo_precision` `region`, and
its `lat` and `lon` are empty. Before, it had `place` and, when a town had the
name of the region, the coordinates of that town (20 events on 27 December
2026). A row with the value `region` can now have a country. If you select the
rows with `geo_precision` `place`, add the rows with `region` and a country to
keep these events. The columns, the tables and the allowed values do not
change. The tag `v2.13.1` is on the commit of the first upload.

### 2.13.0

A new table, `gnss_layer`, in the file `gnss_layer.parquet`: for each period of
the period filter of the app (from one month to all time), the share of each H3 cell of `gnss_interference`,
the two counts that the share comes from and the number of days with a row for the cell. It is computed from the month files of `gnss_interference`,
which do not change. No column and no value of a column of the other tables
changes. The tag `v2.13.0` is on the commit of the first upload.

### 2.12.0

An empty cell of `end_date`, `countries`, `place`, `subcategory`, `actors` and
`attributed_by` has one form: null in `events.parquet`, and an empty field in
`events.csv`. Before, the rows of some sources held an empty text there (`""` in
the CSV file) and the rows of EODI held null. The two forms meant the same, so
no value is lost. The columns, the tables and the allowed values do not change.
The tag `v2.12.0` is on the commit of the first upload.

### 2.11.0

A new table, `threat_actors`, the same as in the open dataset: one row per
threat group, with its aliases and its country of origin. No column of the other
tables changes. The tag `v2.11.0` is on the commit of the first upload.

### 2.10.0

A new context table, `disinformation_cases`, from EUvsDisinfo (a project of the
East StratCom Task Force of the EEAS, reuse authorised with acknowledgement of
the source): one row per case of disinformation that it records, dated from
1 January 2022, in month files. It is not a list of events: no row of `events`
comes from it. The `sources` table has a row for the source. No column and no
value of a column of the other tables changes. The tag `v2.10.0` is on the
commit of the first upload.

### 2.9.0

The rows of the Cyber Events Database of the University of Maryland (CEDB,
non-commercial use by written permission) join this dataset: cyber events with
a European target since 2022, `domain` `cyber`, `source` `cedb`. The `sources`
table has a row for the source. No column and no value of a column changes. The
tag `v2.9.0` is on the commit of the first upload.

### 2.8.0

One new value of an existing column: `region` of `geo_precision`. It marks a row
that names no country, only a region or an organisation of states (for example
`EUROPE`, `EU` or `NATO`); its `countries` is empty. No column changes. The
rows of EuRepoC (European Repository of Cyber Incidents, CC BY-NC 4.0) join
this dataset: cyber incidents with a European receiver, `domain` `cyber`,
`source` `eurepoc`. The `sources` table has a row for the source. The tag
`v2.8.0` is on the commit of the first upload.

### 2.7.0

One new table: `gnss_interference`, the GNSS interference of Stanford GPS Lab, in
month files (`gnss_interference/<YYYY>-<MM>.parquet`). It is a context table: it
has no event, so `events` does not change, and the `sources` table has a row for
the source. See the section "GNSS interference" of this card. No column of
`events` or `quality` changes. The tag `v2.7.0` is on the commit
of the first upload.


### 2.6.0

One new column in `events`, the same as in the other dataset: `drone_presence`.
The values of `event_status` of the EODI rows change as described in the
["Versions" section](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#260) of the other dataset. The files of the versions
before this one have no column `drone_presence`. The tag `v2.6.0` is on the
commit of the first upload.

### 2.5.0

One new column in the `quality` table, the same as in the other dataset:
`cause`. See the ["Versions" section](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#250) of the other dataset. It is blank
in the rows of the runs before this version. The tag `v2.5.0` is on the commit
of the first upload.

### 2.4.0

Two new columns in the `quality` table, the same as in the other dataset:
`downloaded_at` and `updated_by_source`. See the
["Versions" section](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#240) of the other dataset. They are blank in the rows
of the runs before this version. The tag `v2.4.0` is on the commit of the
second upload.

### 2.3.0

The same data as 2.2.0. The version follows the other dataset, which gets a new
table `threat_actors` that this dataset does not have. The tag `v2.3.0` is on
the commit of the first upload.

### 2.2.0

Three new columns, the same as in the other dataset: `cluster_id`,
`n_sources` and `is_canonical`. See the
["Versions" section](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#220) of the other dataset. `cluster_id` can
differ from the one of the other dataset for one incident. The tag `v2.2.0` is
on the commit of the first upload.

### 2.1.0

Schema 2.1.0, with the same columns as the other dataset, [Europe Hybrid
Incidents](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents). See its
["Versions" section](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#versions) for the history of the columns.
