"""Unified event schema shared by every source adapter."""

import hashlib
import re
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import IO

import pandas as pd

from tracker.errors import UserError

SCHEMA_VERSION = "2.14.0"

# First day of the scope of the project, "in Europe since 2022". docs/conf.py reads
# it without importing this module: keep it as date(Y, M, D).
SCOPE_START = date(2022, 1, 1)

# Words of `attributed_by` when the state is the country of origin of the group.
# They stay English in the data, in every language of the app.
ORIGIN_NOTE = "the state being the country of origin of the group"

# Column order of the clean and published tables.
COLUMNS = [
    "event_id",  # "<source>:<native id>", unique across the whole dataset
    "source",  # key of the source, as in the sources table and on the page Sources and licences
    "date",  # event start, YYYY-MM-DD (UTC date when the source gives a time); for a EuRepoC incident with no start date, the 1st of the month of its end date
    "end_date",  # end of a campaign, YYYY-MM-DD, not before date, empty for a single incident
    "date_precision",  # "day", "approximate" (day marked approximate), "month" (on the 1st), "year" (on 1 January)
    "countries",  # ISO 3166-1 alpha-2 codes joined by ";", empty when the row names no country
    "place",  # free-text location: as given by the source, or, for some CEDB and EuRepoC rows, the area that a person of the project read in the source text (curation/cyber_places.csv)
    "lat",  # latitude in decimal degrees, from the source or, when geo_precision is "place", from the GeoNames town that the build finds; empty when there is neither
    "lon",  # longitude in decimal degrees, filled or empty as lat
    "geo_precision",  # "exact" (coordinates from the source), "place" (named place), "country", "sea" (only a sea named, no country), "region" (only a region named: a county, a coast or a sea of one country, a region across several, or an organisation of states)
    "domain",  # field of the event
    "category",  # kind of event; each category belongs to one domain
    "subcategory",  # the source's own label, untouched
    "title",  # one-line description in English
    "event_status",  # is the event itself established?
    "drone_presence",  # does an authority attribute the event to a drone? Empty when the source has no such field
    "actors",  # linked states, ISO 3166-1 alpha-2 codes joined by ";", empty when attribution is none
    "actor_name",  # canonical names of the threat_actors table (for example "APT28") joined by "; ", empty when no name matches a single group
    "attribution",  # how strong the link to the actors is; "none" when nobody attributes the event
    "attributed_by",  # who made the link between the event and the actors
    "url",  # page with details and references
]

# Columns of the published tables only: the build adds them after it makes the
# clusters (docs/decisions/0004-deduplication.md).
CLUSTER_COLUMNS = [
    "cluster_id",  # the incident: event_id of the canonical row of the cluster
    "n_sources",  # number of sources that have a row in the cluster
    "is_canonical",  # true on one row of each cluster: from the first source in the order, the earliest row of that source
]

SEVERAL_ROWS_SOURCES = frozenset({"cedb"})
"""Sources that can have several rows in one cluster, by a merge line only. The
de-duplication and `validate_published` read this set (record 0004, Clusters)."""

PUBLISHED_COLUMNS = [*COLUMNS, *CLUSTER_COLUMNS]

NUMERIC_COLUMNS = ("lat", "lon")

# Text columns where an empty cell and a missing value mean the same. The
# adapters of CEDB, EuRepoC and Leiden write "" and EODI writes null; the build
# publishes null, and `validate_published` refuses "" in these columns.
NULL_WHEN_EMPTY = (
    "end_date",
    "countries",
    "place",
    "subcategory",
    "actors",
    "attributed_by",
)

CLUSTER_TYPES = {"cluster_id": "string", "n_sources": "int64", "is_canonical": "bool"}

CLUSTER_SQL_TYPES = {
    "cluster_id": "VARCHAR",
    "n_sources": "BIGINT",
    "is_canonical": "BOOLEAN",
}
"""SQL type of each cluster column: a family with no row must still write them."""

ACTOR_COLUMNS = [
    "actor",
    "uuid",
    "aliases",
    "country",
    "state_sponsor",
    "country_source",
    "country_url",
    "country_publisher",
    "country_quote",
    "stance_url",
    "stance_publisher",
    "stance_quote",
]
"""Columns of the `threat_actors` table, one row per group."""

COUNTRY_FROM_CLUSTER = "misp-galaxy"
"""`country_source` of a country that the MISP galaxy cluster gives."""

COUNTRY_FROM_CURATION = "curation"
"""`country_source` of a country that `curation/actors.csv` gives."""

# Columns of the sources table, in file order.
SOURCE_COLUMNS = [
    "source",  # key of the source, as in the column source of the other tables
    "title",  # full name of the source
    "kind",  # "live" (each data run reads the source again) or "static" (a frozen copy, updated by hand)
    "homepage",  # page of the source
    "licence",  # terms that let the project publish the data of the source
    "citation",  # credit line to copy when you use the data of the source
]

# Columns of the quality table that the data run writes and the pages read.
QUALITY_SOURCE = "source"  # key of the source
QUALITY_RUN_AT = "run_at"  # time of the data run, ISO 8601, in UTC
QUALITY_ROWS = "rows"  # rows that the source has after the run
QUALITY_ROWS_ADDED = "rows_added"  # rows that the previous run did not have; always 0 for a context table
QUALITY_ROWS_REMOVED = "rows_removed"  # rows of the previous run that are gone; always 0 for a context table
QUALITY_LATEST_EVENT_DATE = "latest_event_date"  # date of the newest event or day
QUALITY_LAST_FETCH_AT = "last_fetch_at"  # time of the last download that worked, also when the file had not changed
QUALITY_DOWNLOADED_AT = "downloaded_at"  # time of the download that gave these rows
QUALITY_UPDATED_BY_SOURCE = "updated_by_source"  # time of the last change that the source states, empty when it states none

DAY_FORMAT = "%Y-%m-%d"
"""`strftime` format of the published dates."""

DOMAINS = [
    "air",
    "sabotage",
    "violence",
    "maritime",
    "cyber",
    "information",
    "espionage",
    "other",
]

CATEGORIES = [
    "drone_overflight",
    "airport_disruption",
    "airspace_incursion",
    "airspace_disruption",
    "sabotage",
    "arson",
    "bomb_or_threat",
    "assassination",
    "cable_or_pipeline_damage",
    "vessel_incident",
    "service_disruption",
    "intrusion",
    "data_theft_or_leak",
    "undetermined_cyber_event",
    "influence_operation",
    "symbolic_vandalism",
    "reconnaissance",
    "instrumentalised_migration",
    "unclassified",
]

# Each category belongs to one domain.
CATEGORY_DOMAINS = {
    "drone_overflight": "air",
    "airport_disruption": "air",
    "airspace_incursion": "air",
    "airspace_disruption": "air",
    "sabotage": "sabotage",
    "arson": "sabotage",
    "bomb_or_threat": "violence",
    "assassination": "violence",
    "cable_or_pipeline_damage": "maritime",
    "vessel_incident": "maritime",
    "service_disruption": "cyber",
    "intrusion": "cyber",
    "data_theft_or_leak": "cyber",
    "undetermined_cyber_event": "cyber",
    "influence_operation": "information",
    "symbolic_vandalism": "information",
    "reconnaissance": "espionage",
    "instrumentalised_migration": "other",
    "unclassified": "other",
}

# "dismissed": the source or an authority denies that the incident happened.
# A drone that is missing or ruled out does not dismiss an incident: see
# DRONE_PRESENCES.
EVENT_STATUSES = ["confirmed", "unconfirmed", "dismissed"]

# EODI's own four words for the drone presence, a fact apart from the event status.
DRONE_PRESENCES = ["confirmed", "not_confirmed", "not_substantiated", "ruled_out"]

# "official": a government, prosecutor, court or intelligence service named the state.
# "assessed": analysts, security researchers, the media, the target or a third party
# name the state, or the source does not say who does.
# "claimed": a group claimed the act and declares its allegiance.
# "none": no source attributes the event to a state.
ATTRIBUTIONS = ["official", "assessed", "claimed", "none"]

# The European states of the data scope: decision record 0002, "European list".
EUROPEAN_STATES = frozenset(
    [
        "AL",
        "AD",
        "AT",
        "BE",
        "BA",
        "BG",
        "HR",
        "CY",
        "CZ",
        "DK",
        "EE",
        "FI",
        "FR",
        "DE",
        "GR",
        "HU",
        "IS",
        "IE",
        "IT",
        "XK",
        "LV",
        "LI",
        "LT",
        "LU",
        "MT",
        "MD",
        "MC",
        "ME",
        "NL",
        "MK",
        "NO",
        "PL",
        "PT",
        "RO",
        "SM",
        "RS",
        "SK",
        "SI",
        "ES",
        "SE",
        "CH",
        "GB",
        "VA",
    ]
)

# A target in one of these territories counts in the state that governs it
# (decision record 0002, "European list"). `place` keeps the name of the source.
EUROPEAN_TERRITORIES = {"GL": "DK", "GI": "GB", "IM": "GB", "GG": "GB"}

DATE_PRECISIONS = ["day", "approximate", "month", "year"]

PRECISION_COVERS = {
    "day": "day",
    "approximate": "day",
    "month": "month",
    "year": "year",
}
"""What a date of each precision covers: a day, a month or a year."""

COVERS_ORDER = ["day", "month", "year"]
"""The values of `PRECISION_COVERS`, from the narrowest to the widest."""

APPROXIMATE = "approximate"
"""The `date_precision` of a day that the source marks as approximate."""

COVERS_FORMAT = {"day": DAY_FORMAT, "month": "%Y-%m", "year": "%Y"}
"""The `strftime` format of a date by what it covers (a value of `PRECISION_COVERS`)."""

COARSE_PRECISIONS = [p for p in DATE_PRECISIONS if PRECISION_COVERS[p] != "day"]
"""The precisions coarser than a day: the date is the first day of its period."""

COARSER_THAN_MONTH = [
    p
    for p in DATE_PRECISIONS
    if COVERS_ORDER.index(PRECISION_COVERS[p]) > COVERS_ORDER.index("month")
]
"""The precisions coarser than a month."""

PERIOD_END = {"month": pd.offsets.MonthEnd(0), "year": pd.offsets.YearEnd(0)}
"""The offset from a date to the last day of its period, for a coarse precision."""


def last_covered_days(dates: pd.Series, precisions: pd.Series) -> pd.Series:
    """The last day that each date covers: a month or year date covers its whole span."""
    ends = dates
    for precision, offset in PERIOD_END.items():
        ends = ends.mask(precisions == precision, dates + offset)
    return ends


def last_covered_day(day: date, precision: str) -> date:
    """The last day that one date covers, by its `date_precision`."""
    offset = PERIOD_END.get(precision)
    return day if offset is None else (pd.Timestamp(day) + offset).date()


GEO_PRECISIONS = ["exact", "place", "country", "sea", "region"]

REQUIRED = [
    "event_id",
    "source",
    "date",
    "date_precision",
    "geo_precision",
    "domain",
    "category",
    "title",
    "event_status",
    "attribution",
    "url",
]

COUNTRIES_PATTERN = r"[A-Z]{2}(;[A-Z]{2})*"

ACTORS_PATTERN = COUNTRIES_PATTERN


def code_list(cell: object) -> list[str]:
    """Read the codes of one `countries` or `actors` cell, in their order.

    Args:
        cell: A cell such as "FR;DE". An empty cell of pandas (`NaN`, `None`)
            is not a string.

    Returns:
        The codes with no empty code; [] when the cell is not a string.
    """
    if not isinstance(cell, str):
        return []
    return [code for code in cell.split(";") if code]


ACTOR_NAME_SEPARATOR = "; "
"""What joins the group names of one `actor_name` cell."""


def name_list(cell: object) -> list[str]:
    """Read the group names of one `actor_name` cell, in their order.

    Args:
        cell: A cell such as "APT28; Sandworm". An empty cell of pandas (`NaN`,
            `None`) is not a string.

    Returns:
        The names with no empty name; [] when the cell is not a string.
    """
    if not isinstance(cell, str):
        return []
    return [name for name in cell.split(ACTOR_NAME_SEPARATOR) if name]


ALLOWED_VALUES = {
    "date_precision": DATE_PRECISIONS,
    "geo_precision": GEO_PRECISIONS,
    "domain": DOMAINS,
    "category": CATEGORIES,
    "event_status": EVENT_STATUSES,
    "drone_presence": DRONE_PRESENCES,
    "attribution": ATTRIBUTIONS,
}


def make_event_id(
    source: str, native_id: str | None = None, key: Sequence[str] = ()
) -> str:
    """Build the identifier of an event, in the form "source:id".

    Use `native_id` when the source documents a stable identifier of its own.
    Otherwise pass the natural key as the parts of `key`. The id is then the
    first 12 hex characters of the SHA-256 of the key.

    Normalisation of the key (a change of it changes every id of every source
    that uses a key): each part is stripped, its runs of whitespace are
    collapsed to one space, and `casefold()` is applied. The parts are joined
    with a vertical bar and encoded as UTF-8.

    Args:
        source: Key of the source in `tracker.sources.SOURCES`.
        native_id: The identifier given by the source, if it documents one.
        key: The parts of the natural key, used when `native_id` is None.

    Returns:
        The identifier, for example "eodi:EODI-2025-00233" or
        "leiden:3f2a9c1b7d04".

    Raises:
        ValueError: Neither `native_id` nor `key` is given.
    """
    if native_id is not None:
        return f"{source}:{native_id}"
    if not key:
        raise ValueError("An event id needs a native id or a key.")
    parts = [re.sub(r"\s+", " ", part.strip()).casefold() for part in key]
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return f"{source}:{digest[:12]}"


def validate(events: pd.DataFrame) -> None:
    """Raise ValueError if `events` does not follow the schema.

    Checks, in order: the columns and their order are exactly `COLUMNS`; there
    is at least one row; no `REQUIRED` cell is missing (NaN, None, or an empty
    or whitespace-only string); `event_id` is unique; `ALLOWED_VALUES`
    columns hold allowed values (a column outside `REQUIRED` may be empty);
    each `category` belongs to the row's `domain`; non-empty `countries` and
    `actors` match `COUNTRIES_PATTERN` and `ACTORS_PATTERN`; `actors` is
    empty exactly when `attribution` is "none"; `date` parses with
    `pd.to_datetime` and `%Y-%m-%d` (so "2025-1-5" passes); a non-empty
    `end_date` parses the same way and is not before `date`; `lat` and `lon`
    are both set or both missing, and in range when set.

    Args:
        events: The events of one source or of all sources.

    Raises:
        ValueError: A check fails.
    """
    if list(events.columns) != COLUMNS:
        raise UserError(f"Unexpected columns: {list(events.columns)}")
    if events.empty:
        raise UserError("No events")

    for column in REQUIRED:
        blank = events[column].astype(str).str.strip() == ""
        missing = (events[column].isna() | blank).sum()
        if missing:
            raise UserError(f"{missing} rows without {column}")

    if not events["event_id"].is_unique:
        raise UserError("Duplicate event_id")

    for column, allowed in ALLOWED_VALUES.items():
        values = events[column]
        if column not in REQUIRED:
            values = values[values.notna() & (values.astype(str).str.strip() != "")]
        unknown = set(values) - set(allowed)
        if unknown:
            raise UserError(f"Unknown {column} values: {sorted(unknown)}")

    mismatched = events[events["category"].map(CATEGORY_DOMAINS) != events["domain"]]
    if not mismatched.empty:
        pairs = sorted(set(zip(mismatched["category"], mismatched["domain"])))
        raise UserError(f"category not in domain: {pairs}")

    for column, pattern in [
        ("countries", COUNTRIES_PATTERN),
        ("actors", ACTORS_PATTERN),
    ]:
        values = events[column].dropna().astype(str)
        bad = values[(values != "") & ~values.str.fullmatch(pattern)]
        if not bad.empty:
            raise UserError(f"Invalid {column} values: {sorted(set(bad))}")

    has_actors = events["actors"].astype("string").fillna("") != ""
    is_none = events["attribution"] == "none"
    if (~is_none & ~has_actors).any():
        raise UserError("attribution other than none needs actors")
    if (is_none & has_actors).any():
        raise UserError("attribution none needs empty actors")

    # Raises ValueError on a date that does not parse with %Y-%m-%d.
    start = pd.to_datetime(events["date"], format=DAY_FORMAT)
    end_text = events["end_date"].astype("string").fillna("")
    has_end = end_text != ""
    end = pd.to_datetime(end_text[has_end], format=DAY_FORMAT)
    if (end < start[has_end]).any():
        raise UserError("end_date before date")

    if (events["lat"].isna() != events["lon"].isna()).any():
        raise UserError("lat and lon must be both set or both empty")
    if not events["lat"].dropna().between(-90, 90).all():
        raise UserError("lat out of range")
    if not events["lon"].dropna().between(-180, 180).all():
        raise UserError("lon out of range")


def validate_published(events: pd.DataFrame) -> None:
    """Raise UserError if a published table does not follow the schema.

    The columns are exactly `PUBLISHED_COLUMNS`, the first ones pass
    `validate`, no column of `NULL_WHEN_EMPTY` holds an empty text, and the
    clusters are sound: each `cluster_id` has one canonical row, only a source of
    `SEVERAL_ROWS_SOURCES` has several rows in one cluster, and `n_sources` is
    the number of sources of the cluster.

    Raises:
        UserError: A check fails.
    """
    if list(events.columns) != PUBLISHED_COLUMNS:
        raise UserError(f"Unexpected columns: {list(events.columns)}")
    validate(events[COLUMNS])
    for column in NULL_WHEN_EMPTY:
        if events[column].eq("").any():
            raise UserError(f"{column} holds an empty text: an empty cell is null")
    if events["cluster_id"].isna().any():
        raise UserError("Rows without cluster_id")
    if not events["cluster_id"].isin(events["event_id"]).all():
        raise UserError("cluster_id is not the event_id of a row")
    canonical = events.groupby("cluster_id")["is_canonical"].sum()
    if not (canonical == 1).all():
        raise UserError("Each cluster needs exactly one canonical row")
    one_row = events[~events["source"].isin(SEVERAL_ROWS_SOURCES)]
    if one_row.duplicated(["cluster_id", "source"]).any():
        raise UserError("A cluster has two rows of one source")
    sources = events.groupby("cluster_id")["source"].nunique()
    expected = events["cluster_id"].map(sources)
    if (events["n_sources"] != expected).any():
        raise UserError("n_sources differs from the sources of the cluster")


def read_csv(source: str | Path | IO[bytes]) -> pd.DataFrame:
    """Read a CSV where only an empty cell is a missing value.

    Texts such as "NA" (Namibia) or "None" are real values, so pandas'
    default list of missing-value texts is switched off.
    """
    return pd.read_csv(
        source,
        keep_default_na=False,
        na_values=[""],
    )
