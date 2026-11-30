"""EuRepoC, Global Dataset of Cyber Incidents - static source.

Pinned to version 1.3.2 (Zenodo record 14965395, licence CC BY-NC 4.0).
`extract` reads the record and stops, with the record id in the message, when
the licence or the version is not the pinned one, when the latest version is
another record, or when a newer record of the same title exists, so a new
version never enters the data without a review. It then downloads the global
and the attribution CSV files and checks their md5 against the record. Only
`extract` uses the network. When a new version is published: check its
licence, read its handbook for new labels, set `PINNED_VERSION` and
`RECORD_ID`, run `tracker ingest`, and update the citation (see
docs/maintainer.md). https://doi.org/10.5281/zenodo.14965395
"""

import hashlib
import json
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

from tracker.errors import UserError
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
