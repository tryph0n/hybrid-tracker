# Load the data

Read the table of events with pandas. You need no account and no token, only the
packages `pandas`, `pyarrow` and `huggingface_hub`:

```python
import pandas as pd

events = pd.read_parquet("hf://datasets/sam-bot/europe-hybrid-incidents/events.parquet")
print(len(events[events["is_canonical"]]))
```

This prints the number of incidents. Several rows can record the same incident, and
`is_canonical` is true for only one of these rows.

The [data dictionary](data-dictionary.md) explains each column. Its section
[Tables](data-dictionary.md#tables) lists the other files. For a table with one file
for each month, put the name of its folder, such as `disinformation_cases`, in place
of `events.parquet`.

You can also read the data with [DuckDB](#duckdb), with the
[`datasets` library](#the-datasets-library) or with [HTTP requests](#http-requests).

## Choose a dataset

There are two public datasets on Hugging Face. The table `events` has the same
columns in both:

| Dataset | Licence | Rows |
| --- | --- | --- |
| Open: [`sam-bot/europe-hybrid-incidents`](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents) | CC BY 4.0 | The sources with an open licence |
| NonCommercial: [`sam-bot/europe-hybrid-incidents-nc`](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc) | CC BY-NC 4.0 | Every source |

For commercial use, take the open dataset. The examples of this page read it. To read
the NonCommercial dataset, add `-nc` to the name.

Both licences ask you to credit the sources. The card of each dataset gives the text
to copy:

- Open dataset:
  [Sources and licence](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#sources-and-licence)
  and [Citation](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#citation).
- NonCommercial dataset:
  [Sources and licence](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc#sources-and-licence)
  and [Citation](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc#citation).

[Sources in the data](sources.md#in-the-data) lists the sources of each dataset.

## Pin a version

The rows change at each data run. For the newest data, read the address with no
version, as above. For an analysis that must give the same result again, put a version
tag after the name of the dataset:

```python
import pandas as pd

events = pd.read_parquet(
    "hf://datasets/sam-bot/europe-hybrid-incidents@v2.13.0/events.parquet"
)
print(len(events[events["is_canonical"]]))
```

A tag gives the rows of one upload of that version, not the newest ones. To keep the
rows of today, use the id of the last commit in place of the tag. The Hub lists the
commits of the
[open dataset](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents/commits/main)
and of the
[NonCommercial dataset](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc/commits/main).

Write the tag in the address. A `revision` in `storage_options` has no effect: pandas
reads the newest data and gives no error.

The card of each dataset lists its versions
([open](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents#versions),
[NonCommercial](https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc#versions)).
The first three tags of the open dataset, `v1.0.0`, `v2.0.0` and `v2.1.0`, have no
`events.parquet`.

## DuckDB

DuckDB runs SQL on the file. Install the package `duckdb`:

```python
import duckdb

duckdb.sql("INSTALL httpfs; LOAD httpfs;")
incidents = duckdb.sql("""
    SELECT domain, count(DISTINCT cluster_id) AS incidents
    FROM 'hf://datasets/sam-bot/europe-hybrid-incidents/events.parquet'
    GROUP BY domain
    ORDER BY incidents DESC
""")
print(incidents.fetchall())
```

The first statement downloads the DuckDB extension that reads remote files. The query
counts the incidents of each domain
([how to count them](data-dictionary.md#cluster-columns)). A tag goes in the address,
as with pandas. For a table with one file for each month, end the address with
`disinformation_cases/*.parquet`.

pandas and DuckDB download the file again each time. To read it many times, save a
copy, for example with `events.to_parquet("events.parquet")`.

## The `datasets` library

Install the package `datasets`:

```python
from datasets import load_dataset

events = load_dataset("sam-bot/europe-hybrid-incidents", "events", split="train")
print(events.num_rows)
```

This prints the number of rows, not of incidents.

The second argument is the name of the table, and `train` is the only split.
`events.to_pandas()` gives a pandas table. The library keeps the files on your disk. To
pin a version, add `revision="v2.13.0"`.

## HTTP requests

The [dataset viewer](https://huggingface.co/docs/dataset-viewer/index) of Hugging Face
gives rows as JSON, so you can read them from any language. It always gives the newest
data: you cannot pin a version.

Read rows by position. One answer has at most 100 rows, and its field `num_rows_total`
gives the size of the table:

```bash
curl "https://datasets-server.huggingface.co/rows?dataset=sam-bot/europe-hybrid-incidents&config=events&split=train&offset=0&length=100"
```

Read the rows that match a condition:

```bash
curl --get "https://datasets-server.huggingface.co/filter?dataset=sam-bot/europe-hybrid-incidents&config=events&split=train" \
  --data-urlencode "where=\"domain\"='sabotage'"
```

Read the rows that contain a word:

```bash
curl "https://datasets-server.huggingface.co/search?dataset=sam-bot/europe-hybrid-incidents&config=events&split=train&query=drone"
```

`filter` and `search` need an index, which the service builds after a change of the
data. When the answer is an error such as `the dataset index is loading`, or when no
answer comes, send the request again after a minute.
