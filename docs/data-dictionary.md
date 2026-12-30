# Data dictionary

The data lists hybrid incidents reported in Europe since 2022: drone flights,
sabotage, cyber attacks, influence operations and other hostile acts, as public
sources record them. It also holds a few cyber campaigns that began earlier and
were still active in 2022. Two public datasets hold the data, the open dataset
and the NonCommercial dataset. [Load the data](load-the-data.md) shows how to
choose one and how to read it.

## Reading the data

A reported incident is not a confirmed one, and a confirmed one is not an
attribution. Four fields keep these questions apart:

- `event_status`: is the event itself established (`confirmed`, `unconfirmed`,
  `dismissed`)?
- `drone_presence`: does an authority attribute the event to a drone
  (`confirmed`, `not_confirmed`, `not_substantiated`, `ruled_out`)? It is empty
  for a source with no such field.
- `actors`: which states does a source link to the event? It is empty when nobody
  attributes the event.
- `attribution`: how strong is that link (`official` for an authority, `assessed`
  for analysts, security researchers, the media, the target or a third party, or
  when the source does not say who, `claimed` for a group, `none`)?
  `attributed_by` names who made the link.

The dashboard hides the `dismissed` events by default, so it shows fewer events
than the files hold.

### Scope

The table `events` holds the events in, or aimed at, one of the European states
below, from {{ start_day }}. Attribution never decides what is in: an event that
nobody attributes is in the data too. Terrorism and common crime with no link to a
state stay out. [Decision record 0002](decisions/0002-schema-v2.md#inclusion-rule)
gives the reasons. The one exception is a few EuRepoC cyber campaigns that began
before {{ start_day }} and were still active in 2022: they come in with the start
that the source gives (`curation/eurepoc_starts.csv`), and the charts leave them
out of their bars.

{{ european_states }}.

Some events name no state, only a sea or a region such as the European Union.
Their `countries` is empty.

A CEDB target in Greenland counts in Denmark, and a CEDB target in Gibraltar, the Isle of
Man or Guernsey counts in the United Kingdom. `place` keeps the name that the
source gives. For some CEDB and EuRepoC rows that name no target country, a person
of the project gave the area, or the state, from the text of the source, in
`curation/cyber_places.csv`.

### Known limits

- Rows of one source are not joined
  ([#147](https://github.com/tryph0n/hybrid-tracker/issues/147)), except rows of the
  Cyber Events Database (CEDB). An incident that EODI, Leiden or EuRepoC records
  twice counts twice.
- The join rule does not match the cyber rows, so a person joins the ones that record
  [one cyber incident](decisions/0004-deduplication.md#one-cyber-incident). A new CEDB
  row that repeats a recorded incident counts twice until then.
- A cyber row on a whole wave of attacks counts beside the rows of its targets.
- Each source covers its own period, so a rise in the counts can come from a source
  that starts, not from more incidents.
- The Cyber Events Database changed its collection method in January 2025. It also
  misses an estimated 40 to 60 records of June 2025, after a network outage.
- Some sources give only the month or the year of an event. Its `date` is then the
  1st of the month or 1 January, and `date_precision` says so. A filter that starts
  in the middle of a month leaves such an event out.
- A EuRepoC incident with no start date takes the 1st of the month of its end date,
  with the precision `month`.

## Tables

A data run updates both datasets once a day. This table gives each file, what one
row of it is, and the dataset that holds it.

| File | One row is | Dataset |
| --- | --- | --- |
| `events.parquet`, `events.csv` | One event, as one source records it. Both files hold the same rows. | both |
| `disinformation_cases/<YYYY>-<MM>.parquet` | One [disinformation case](#disinformation-cases). | both |
| `gnss_interference/<YYYY>-<MM>.parquet` | One map cell on one day, with its [GNSS interference](#gnss-interference). | NonCommercial |
| `gnss_layer.parquet` | One map cell over one period, with its [GNSS interference](#gnss-interference). | NonCommercial |
| `threat_actors.parquet` | One [threat group](#threat-actors). | both |
| `sources.parquet` | One source of the dataset. | both |
| `quality.parquet` | One source in one data run. | both |

The tables on disinformation and on GNSS interference are context tables: they hold
no event, and no column joins them to `events`. `disinformation_cases` and
`gnss_interference` have one file for each month.

The schema version is {{ schema_version }} today. Version 1.0.0 used other column
names: the section
[Versions](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#versions)
of the dataset card gives the change of each version.

### Sources table

`sources` has one row for each source of the dataset, with these columns:

{{ sources_table }}

[Sources and licences](sources.md) gives the same keys, with the sources that are
not in the data.

### Quality table

`quality` has one row for each source and each data run, so you can follow how a
source changes:

{{ quality_table }}

The counts are those of the source, before the project adds the
[coordinates of a town](#columns) and joins the sources.

## Columns

The table `events` has these columns, in this order, then the
[cluster columns](#cluster-columns).

```{container} columns-table
{{ columns_table }}
```

An empty cell is null in the Parquet file and an empty field in the CSV file.

Some coordinates are approximate. When a source names a place as "Name, Country",
with one country and no coordinates, the project adds the coordinates of the
GeoNames town of that name in that country. `geo_precision` is then `place`. When
no town has that name, `lat` and `lon` stay empty. Coordinates that a source gives
never change.

When a source places an event only in a region, `geo_precision` is `region`, and
`lat` and `lon` are empty, also when the place has the name of a town. The source
does not say where in the region the event took place.

## Cluster columns

Two sources can record the same incident, and one source can record it in several
rows. The rows of one incident form a cluster, and three columns describe it:

{{ cluster_columns_table }}

Two rows of different sources join one cluster when all of these are true:

- They share a country.
- Their dates overlap or are one day apart. A date known to the month or the year
  covers that whole month or year.
- Both have coordinates, less than 25 km apart, or the place of one is in the title
  of the other and the two titles are similar.

The project corrects some pairs by hand. It also joins by hand the rows of the
[Cyber Events Database](sources.md) (CEDB) that record one incident, with each
other or with a row of another source. So a cluster can hold several CEDB rows, and at
most one row of each other source. The domain is not a condition, because
two sources can put one incident in two domains. [Decision record
0004](decisions/0004-deduplication.md) gives the reasons and the measures.

To count incidents:

- In total, count the rows where `is_canonical` is true.
- By domain, count the distinct `cluster_id` of each `domain`, as the dashboard
  does. An incident with two domains counts in both, so the sum can be higher than
  the total.

The rows of one cluster can also differ in status or attribution. The canonical row
gives the incident its id, not the right value of the other fields.

For an incident with several CEDB rows, no column gives the number of records or the
period. Get them from the rows that share its `cluster_id`:

- The number of records is the number of these rows. `n_sources` counts the sources.
- For the first and the last day, take the rows that have the `source` of the canonical
  row. The first day is the earliest `date`: it is the `date` of the canonical row. The
  last day is the latest `end_date`, or `date` when `end_date` is empty.

To keep a reference to an incident, store an `event_id`, not a `cluster_id`. The
`cluster_id` of an incident can change from one data run to the next:

- when a row of another source joins the cluster and becomes the canonical row;
- when an earlier CEDB row joins an incident of CEDB rows only;
- when the canonical row leaves the cluster, or gets a new `event_id` (the
  `event_id` of a Leiden row changes with its text);
- when the project changes the join rule, the order of the sources or a correction
  made by hand.

Do not join the two datasets on `cluster_id`: each one makes its own clusters, so
one incident can have two ids.

## GNSS interference

GNSS is satellite navigation, such as GPS. The Stanford GPS Lab counts the aircraft
with low navigation quality, which can be a sign of interference. The table
`gnss_interference` gives these counts by day and by cell of the H3 grid
(resolution 4, 1,770 km2 on average), for the cells whose centre is in latitude
{{ lat_range }} and longitude {{ lon_range }}.

| Column | Meaning |
| --- | --- |
| `day` | The day of the daily file of the source (UTC). |
| `h3_index` | The H3 cell, as the source gives it. |
| `low_quality_count` | Aircraft whose ADS-B position messages report a Navigation Integrity Category below 7, a proxy for poor GNSS reception. |
| `total_aircraft_count` | All aircraft seen in the cell that day. |
| `low_quality_percent` | `low_quality_count` / `total_aircraft_count` x 100. The project computes it, the source does not give it. |

Before you use these counts:

- They are aircraft-hours, not distinct aircraft. A daily count is the sum of 24
  hourly counts, so an aircraft seen in a cell during 3 hours counts 3 times.
- No row means no data, not no interference. A cell with no aircraft that day has no
  row.
- The last {{ recheck_days }} days can still change, because each data run reads them again.

### The layer file

`gnss_layer` gives the same counts over four periods, so you do not need to sum the
month files. One row is one cell over one period. A period ends on the day of the
data run (UTC).

| Column | Meaning |
| --- | --- |
| `period` | The period: `all` (all time), `12m` (365 days), `90d` or `30d`. |
| `first_day` | The first day of the period that has a row in `gnss_interference`. |
| `last_day` | The last day of the period that has a row in `gnss_interference`, about 2 days before the data run. |
| `h3_index` | The H3 cell, as in `gnss_interference`. |
| `low_quality_percent` | `low_quality_count` / `total_aircraft_count` x 100, on the two sums of this table. It is not the mean of the daily percentages, which would give a day with 2 aircraft the weight of a day with 2,000. |
| `low_quality_count` | The sum of `low_quality_count` over the days of the period. |
| `total_aircraft_count` | The sum of `total_aircraft_count` over the days of the period. |
| `days_with_data` | The number of days of the period on which the cell has a row in `gnss_interference`. |

A cell with no data in a period has no row for it. The file gives the id of each
cell, not its shape.

## Disinformation cases

A row of `disinformation_cases` is a claim that EUvsDisinfo records as
disinformation, not an incident. EUvsDisinfo is a project of the East StratCom Task
Force of the European External Action Service. The table holds its cases dated from
{{ start_day }}.

| Column | Meaning |
| --- | --- |
| `case_id` | The identifier of the case at EUvsDisinfo, as text. |
| `day` | The date of the case, as EUvsDisinfo gives it. |
| `countries_discussed` | The countries that the claim is about, not the place of an attack: alpha-2 codes (ISO 3166-1, plus `XK` for Kosovo) joined by `;`. `Baltic states` gives three codes (`EE`, `LV`, `LT`), and a part of Georgia (`Georgian region of Abkhazia`) gives the code of Georgia (`GE`). Any other region (for example `EU`) and a former state (for example `USSR`) give no code, so a case that names only these has an empty cell. |
| `title` | The headline of the case as EUvsDisinfo writes it. It sums up the claim, and it is not a statement of fact. |
| `url` | The page of the case on `euvsdisinfo.eu`. |

The rows can change after their first publication:

- Each data run reads the last {{ head_days }} days again. A full read of every case comes every
  {{ full_interval }}, or later when one fails.
- Between two full reads, the table keeps an older case as it was, also when
  EUvsDisinfo edits or removes it.
- When EUvsDisinfo removes a case during a full read, the table can miss one other
  case until the next full read.

## Threat actors

`threat_actors` lists threat groups with their other names and their country, from
the [MISP galaxy](https://github.com/MISP/misp-galaxy) and from research of the
project. The names in `actor_name` of `events` are names of the column `actor`.

The country is where the group is based. It is not proof that this state sponsors
the group, and the project never takes `actors` or `attribution` from it.

| Column | Meaning |
| --- | --- |
| `actor` | Canonical name of the group. |
| `uuid` | UUID of the group in the MISP galaxy. Empty for a group that the project adds. |
| `aliases` | Other names of the group, as a list. |
| `country` | ISO 3166-1 alpha-2 code of the country where the group is based. Empty when no source gives it. |
| `state_sponsor` | ISO 3166-1 alpha-2 code of the suspected state sponsor that the MISP galaxy gives. Empty when it gives none. |
| `country_source` | Where `country` comes from: `misp-galaxy`, or `curation` for the research of the project. |
| `country_url` | The public page that says that the group is based in, or operates from, the country. |
| `country_publisher` | The publisher of that page. |
| `country_quote` | The exact words of that page. They give the strength of the source, for example "likely based in Russia". |
| `stance_url` | A public page that calls the group pro-Russian. |
| `stance_publisher` | The publisher of that page. |
| `stance_quote` | The exact words of that page. |

The six columns from `country_url` to `stance_quote` are filled only when
`country_source` is `curation`.
