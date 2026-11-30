"""EuRepoC, Global Dataset of Cyber Incidents - static source.

Pinned to version 1.3.2 (Zenodo record 14965395, licence CC BY-NC 4.0).
`extract` reads the record and stops, with the record id in the message, when
the licence or the version is not the pinned one, when the latest version is
another record, or when a newer record of the same title exists, so a new
version never enters the data without a review. It then downloads the global
and the attribution CSV files and checks their md5 against the record. Only
`extract` uses the network. `select_incidents` applies the scope rule of the
sources: European receivers from 1 January 2022, and no incident whose
initiators are all out of scope. When a new version is published: check its
licence, read its handbook for new labels, set `PINNED_VERSION` and
`RECORD_ID`, run `tracker ingest`, and update the citation (see
docs/maintainer.md). https://doi.org/10.5281/zenodo.14965395
"""

import hashlib
import io
import json
import urllib.parse
import urllib.request
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, NamedTuple

import pandas as pd
import pycountry

from tracker.errors import UserError
from tracker.schema import EUROPEAN_STATES
from tracker.store import Payload

RECORD_ID = 14965395
PINNED_VERSION = "1.3.2"
LICENCE_ID = "cc-by-nc-4.0"
TITLE = "Global Dataset of Cyber Incidents"
API = "https://zenodo.org/api/records"
RECORD_URL = f"{API}/{RECORD_ID}"
SEARCH_URL = (
    f"{API}?q={urllib.parse.quote(chr(34) + TITLE + chr(34))}"
    "&sort=mostrecent&size=20&all_versions=true"
)
FILE_URL = f"{API}/{{record}}/files/{{name}}/content"
HEADERS = {"User-Agent": "hybrid-tracker (open-data dashboard)"}

RECORD_NAME = "record.json"
GLOBAL_NAME = "eurepoc_global_dataset.csv"
ATTRIBUTION_NAME = "eurepoc_attribution_dataset.csv"
FILE_PREFIXES = {
    "eurepoc_global_dataset": GLOBAL_NAME,
    "eurepoc_attribution_dataset": ATTRIBUTION_NAME,
}

SCOPE_START = date(2022, 1, 1)
REGION_CODES = frozenset({"EUROPE", "EU", "NATO", "WESTEU", "NORTHEU", "BALKANS"})
NON_ISO_CODES = frozenset(
    {
        "#N/A",
        "ASIA",
        "BALKANS",
        "CENTAM",
        "CENTAS",
        "EASIA",
        "EASTEU",
        "EU",
        "EUROPE",
        "GULFC",
        "MEA",
        "MENA",
        "NAF",
        "NATO",
        "NEA",
        "NORTHEU",
        "Not available",
        "OC",
        "SASIA",
        "SCS",
        "SEA",
        "WESTEU",
        "world",
    }
)
TRACKED_STATES = frozenset({"RU", "BY", "CN", "IR", "KP"})

STATE_CATEGORIES = frozenset({"State", "State affiliated actor"})
EXCLUDED_CATEGORIES = frozenset({"Individual hacker(s)"})
EXCLUDED_SUBCATEGORIES = frozenset({"Criminal(s)", "Terrorist(s)"})
FOR_HIRE = (
    "Private technology companies / hacking for hire groups without state "
    "affiliation / research entities"
)
SUGGESTED = (
    "Non-state-group, state-affiliation suggested (widely held view for the "
    "attributed initiator (group), but not invoked in this case)"
)
INITIATOR_CATEGORIES = (
    STATE_CATEGORIES
    | EXCLUDED_CATEGORIES
    | {
        "Non-state-group",
        "Other",
        "Unknown",
        "Not attributed",
    }
)
INITIATOR_SUBCATEGORIES = EXCLUDED_SUBCATEGORIES | {
    FOR_HIRE,
    "",
    "Not available",
    "Hacktivist(s)",
    "Ethnic actors",
    "Religious actors",
    SUGGESTED,
}

NO_START_DATE = "Not available"


class Selection(NamedTuple):
    """The incidents of the scope, and the counts for the pull request."""

    incidents: pd.DataFrame
    counts: dict[str, int]


def get_bytes(url: str) -> bytes:
    """Read an answer of the Zenodo API, as it is served (60 s timeout)."""
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=60) as response:
        content: bytes = response.read()
    return content


def get_json(url: str) -> dict[str, Any]:
    """Read a JSON answer of the Zenodo API (60 s timeout)."""
    answer: dict[str, Any] = json.loads(get_bytes(url))
    return answer


def parse_time(text: str) -> datetime:
    """Read a Zenodo `created` time (ISO 8601 with an offset)."""
    return datetime.fromisoformat(text)


def check_record(record: dict[str, Any]) -> None:
    """Stop unless the record is the pinned version under the pinned licence.

    Args:
        record: The JSON answer of `RECORD_URL`.

    Raises:
        UserError: The licence id is not `LICENCE_ID`, or the version is not
            `PINNED_VERSION`. The message holds the record id.
    """
    metadata = record["metadata"]
    licence = metadata["license"]["id"]
    if licence != LICENCE_ID:
        raise UserError(
            f"Record {record['id']}: the licence is {licence!r}, not {LICENCE_ID!r}"
        )
    if metadata["version"] != PINNED_VERSION:
        raise UserError(
            f"Record {record['id']}: the version is {metadata['version']!r}, "
            f"the adapter is pinned to {PINNED_VERSION}"
        )


def check_latest(latest: dict[str, Any]) -> None:
    """Stop unless the latest version of the record is the pinned record.

    Args:
        latest: The JSON answer of `links.latest` of the pinned record.

    Raises:
        UserError: The latest version is another record. The message holds
            its id.
    """
    if latest["id"] != RECORD_ID:
        raise UserError(
            f"Record {latest['id']} is the latest version, the adapter is "
            f"pinned to record {RECORD_ID}: review it, then change "
            "PINNED_VERSION, RECORD_ID and the citation"
        )


def check_newer(search: dict[str, Any], created: str) -> None:
    """Stop when a record of the same title is newer than the pinned one.

    EuRepoC changed the record and the concept between versions, so
    `links.latest` alone does not find each new version.

    Args:
        search: The JSON answer of `SEARCH_URL`.
        created: The `created` time of the pinned record.

    Raises:
        UserError: A record titled `TITLE` was created after the pinned one.
            The message holds its id.
    """
    pinned = parse_time(created)
    for hit in search["hits"]["hits"]:
        if hit["metadata"]["title"] == TITLE and parse_time(hit["created"]) > pinned:
            raise UserError(
                f"Record {hit['id']} is titled {TITLE!r} and is newer than "
                f"record {RECORD_ID}: review it, then change PINNED_VERSION, "
                "RECORD_ID and the citation"
            )


def select_files(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Find the global and the attribution CSV files of the record.

    The names change between versions and `.xlsx` copies share the prefixes,
    so a file is found by its prefix and the suffix `.csv`.

    Args:
        record: The JSON answer of `RECORD_URL`.

    Returns:
        The file entry of the record, by stored name (`GLOBAL_NAME`,
        `ATTRIBUTION_NAME`).

    Raises:
        UserError: A file is missing or found more than once.
    """
    found: dict[str, dict[str, Any]] = {}
    for entry in record["files"]:
        key = entry["key"]
        for prefix, name in FILE_PREFIXES.items():
            if key.startswith(prefix) and key.endswith(".csv"):
                if name in found:
                    raise UserError(
                        f"Record {record['id']}: two files match {prefix!r}"
                    )
                found[name] = entry
    missing = set(FILE_PREFIXES.values()) - set(found)
    if missing:
        raise UserError(f"Record {record['id']}: no file for {sorted(missing)}")
    return found


def extract() -> list[Payload]:
    """Check the record, then download the two CSV files as they are served.

    Returns:
        Three payloads: `GLOBAL_NAME`, `ATTRIBUTION_NAME` and `RECORD_NAME`
        (the record answer, which holds the version and the dates).

    Raises:
        OSError: A request failed.
        UserError: The record, its latest version or a newer record is not
            the expected one, a file is missing, or an md5 does not match.
    """
    record_bytes = get_bytes(RECORD_URL)
    record = json.loads(record_bytes)
    check_record(record)
    check_latest(get_json(record["links"]["latest"]))
    check_newer(get_json(SEARCH_URL), record["created"])
    payloads = []
    for name, entry in select_files(record).items():
        url = FILE_URL.format(record=RECORD_ID, name=urllib.parse.quote(entry["key"]))
        content = get_bytes(url)
        expected = entry["checksum"].removeprefix("md5:")
        if hashlib.md5(content).hexdigest() != expected:
            raise UserError(
                f"Record {RECORD_ID}: the md5 of {entry['key']} does not match "
                "the record"
            )
        payloads.append(Payload("eurepoc", name, content, url, 200))
    payloads.append(Payload("eurepoc", RECORD_NAME, record_bytes, RECORD_URL, 200))
    return payloads


def read_csv(content: bytes) -> pd.DataFrame:
    """Read a CSV file with each cell as a string and no missing-value text.

    `NA` is Namibia, and the data writes `Not available`, `Unknown`,
    `Not attributed` and `#N/A`.
    """
    return pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)


def split_receivers(codes: str, names: str, incident_id: str) -> list[tuple[str, str]]:
    """Pair each receiver code with the name at the same position.

    Args:
        codes: `receiver_country_alpha_2_code`, joined by `;`.
        names: `receiver_country`, joined by `;`.
        incident_id: For the message.

    Returns:
        The (code, name) pairs, in the order of the file.

    Raises:
        UserError: The row has not as many codes as names, or a code is not
            an ISO 3166-1 alpha-2 code, `XK` or a code of `NON_ISO_CODES`.
    """
    code_list = codes.split(";")
    name_list = names.split(";")
    if len(code_list) != len(name_list):
        raise UserError(
            f"Incident {incident_id}: {len(code_list)} receiver codes for "
            f"{len(name_list)} names"
        )
    for code in code_list:
        known = (
            code == "XK"
            or code in NON_ISO_CODES
            or pycountry.countries.get(alpha_2=code) is not None
        )
        if not known:
            raise UserError(f"Incident {incident_id}: unknown receiver code {code!r}")
    return list(zip(code_list, name_list, strict=True))


def check_labels(attributions: pd.DataFrame) -> None:
    """Stop on an initiator category or subcategory that the adapter does not know.

    Raises:
        UserError: A label is not in `INITIATOR_CATEGORIES` or
            `INITIATOR_SUBCATEGORIES`.
    """
    for column, known in (
        ("initiator_category", INITIATOR_CATEGORIES),
        ("initiator_subcategory", INITIATOR_SUBCATEGORIES),
    ):
        unknown = sorted(set(attributions[column]) - known)
        if unknown:
            raise UserError(f"Unknown {column}: {unknown}")


def initiator_states(row: pd.Series) -> set[str]:
    """The codes of an attribution row, from `initiator_alpha_2` (joined by commas)."""
    return {code.strip() for code in row["initiator_alpha_2"].split(",")}


def excluded_rows(rows: pd.DataFrame) -> list[bool]:
    """Tell, for each attribution row of one incident, whether it is excluded.

    A row is excluded for the subcategory `Criminal(s)` or `Terrorist(s)`, the
    category `Individual hacker(s)`, or a hack-for-hire row with no state link:
    no other row of the incident has the category `State` or `State affiliated
    actor` and names a state of `TRACKED_STATES`.
    """
    linked = any(
        row["initiator_category"] in STATE_CATEGORIES
        and initiator_states(row) & TRACKED_STATES
        for _, row in rows.iterrows()
    )
    return [
        row["initiator_category"] in EXCLUDED_CATEGORIES
        or row["initiator_subcategory"] in EXCLUDED_SUBCATEGORIES
        or (row["initiator_subcategory"] == FOR_HIRE and not linked)
        for _, row in rows.iterrows()
    ]


def select_incidents(files: Mapping[str, bytes]) -> Selection:
    """Select the incidents of the scope from the two stored CSV files.

    Reads nothing but `files`: no network. An incident is in scope when its
    `start_date` is on or after `SCOPE_START` and its receiver codes hold a
    European state or a code of `REGION_CODES`. It is dropped when it has
    attribution rows and each one is excluded (see `excluded_rows`); an
    incident with no attribution row is kept.

    Args:
        files: The bytes of the payloads, by name: `GLOBAL_NAME` and
            `ATTRIBUTION_NAME`.

    Returns:
        The kept rows of the global file (strings), and the counts:
        `no_start_date`, `in_scope`, `with_country`, `region_only`,
        `every_initiator_excluded` and `kept`.

    Raises:
        KeyError: A file or a column is missing.
        UserError: A receiver row does not line up or has an unknown code, or
            an initiator label is unknown.
    """
    incidents = read_csv(files[GLOBAL_NAME])
    attributions = read_csv(files[ATTRIBUTION_NAME])
    check_labels(attributions)
    receivers = [
        split_receivers(
            row["receiver_country_alpha_2_code"],
            row["receiver_country"],
            row["incident_id"],
        )
        for _, row in incidents.iterrows()
    ]
    has_date = incidents["start_date"] != NO_START_DATE
    starts = pd.to_datetime(incidents["start_date"].where(has_date), format="%d.%m.%Y")
    codes = [{code for code, _ in pairs} for pairs in receivers]
    european = pd.Series(
        [bool(found & (EUROPEAN_STATES | REGION_CODES)) for found in codes],
        index=incidents.index,
    )
    country = pd.Series(
        [bool(found & EUROPEAN_STATES) for found in codes], index=incidents.index
    )
    in_scope = has_date & (starts >= pd.Timestamp(SCOPE_START)) & european
    by_incident = dict(tuple(attributions.groupby("incident_id")))
    scoped = incidents[in_scope]
    dropped = pd.Series(
        [
            scoped_id in by_incident and all(excluded_rows(by_incident[scoped_id]))
            for scoped_id in scoped["incident_id"]
        ],
        index=scoped.index,
        dtype=bool,
    )
    kept = scoped[~dropped]
    counts = {
        "no_start_date": int((~has_date).sum()),
        "in_scope": len(scoped),
        "with_country": int(country[in_scope].sum()),
        "region_only": int((~country[in_scope]).sum()),
        "every_initiator_excluded": int(dropped.sum()),
        "kept": len(kept),
    }
    return Selection(kept.reset_index(drop=True), counts)
