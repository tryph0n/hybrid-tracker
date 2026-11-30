"""EuRepoC, Global Dataset of Cyber Incidents - static source.

Pinned to version 1.3.2 (Zenodo record 14965395, licence CC BY-NC 4.0).
`extract` reads the record and stops, with the record id in the message, when
the licence or the version is not the pinned one, when the latest version is
another record, or when a newer record of the same title exists, so a new
version never enters the data without a review. It then downloads the global
and the attribution CSV files and checks their md5 against the record. Only
`extract` uses the network. `select_incidents` applies the scope rule of the
sources: European receivers from 1 January 2022, and no incident whose
initiators are all out of scope. `incident_attribution` gives the level,
`actors` and `attributed_by` of an incident from its attribution rows, and
the raw initiator names that `canonical_names` turns into group names at
build time (the clean table is private). When
a new version is published: check its licence, read its handbook for new
labels, set `PINNED_VERSION` and `RECORD_ID`, run `tracker ingest`, and update
the citation (see docs/maintainer.md). Add each new `attributing_actor` value
of the `official` rows to `OFFICIAL_ACTORS` (the ingest stops on an unknown
value): write the office in place of the name of a person, because a new
version can bring the name of a private individual into them.
https://doi.org/10.5281/zenodo.14965395
"""

import hashlib
import io
import json
import logging
import re
import urllib.parse
import urllib.request
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any, NamedTuple

import pandas as pd
import pycountry

from tracker import actors
from tracker.errors import UserError
from tracker.schema import COLUMNS, EUROPEAN_STATES
from tracker.store import Payload

logger = logging.getLogger(__name__)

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


def is_state_code(code: str) -> bool:
    """Tell whether a code is an ISO 3166-1 alpha-2 code, or `XK` (Kosovo)."""
    return code == "XK" or (
        code.isupper() and pycountry.countries.get(alpha_2=code) is not None
    )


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
        if code not in NON_ISO_CODES and not is_state_code(code):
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
    links = [
        row["initiator_category"] in STATE_CATEGORIES
        and bool(initiator_states(row) & TRACKED_STATES)
        for _, row in rows.iterrows()
    ]
    return [
        row["initiator_category"] in EXCLUDED_CATEGORIES
        or row["initiator_subcategory"] in EXCLUDED_SUBCATEGORIES
        or (
            row["initiator_subcategory"] == FOR_HIRE
            and not any(link for j, link in enumerate(links) if j != i)
        )
        for i, (_, row) in enumerate(rows.iterrows())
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


LEVELS = ("official", "assessed", "claimed", "none")
NON_STATE_TOKENS = (NON_ISO_CODES - {"Not available"}) | {"Not attributed", "Unknown"}
ORIGIN_CATEGORIES = frozenset({"Non-state-group", "Unknown", "Other"})
ORIGIN_SUBCATEGORIES = frozenset({"Hacktivist(s)", "Ethnic actors", "Religious actors"})
NOT_AVAILABLE = "Not available"
SUFFIX = "as recorded in the EuRepoC dataset (K. Zettl-Schabath et al.)"
ORIGIN_NOTE = "the state being the country of origin of the group"

BASIS_LEVELS = {
    "Attribution by receiver government / state entity": "official",
    "Attribution by EU institution/agency": "official",
    "Attribution by international organization": "official",
    "Attacker confirms": "claimed",
    "IT-security community attributes attacker": "assessed",
    "Receiver attributes attacker": "assessed",
    "Media-based attribution": "assessed",
    "Attribution by third-party": "assessed",
    "Contested attribution": "assessed",
    NOT_AVAILABLE: "none",
}
BASIS_WORDS = {
    "Attribution by receiver government / state entity": (
        "a government body of the target state"
    ),
    "Attribution by EU institution/agency": "an EU institution or agency",
    "Attribution by international organization": "an international organisation",
    "Receiver attributes attacker": "the target",
    "IT-security community attributes attacker": "IT-security researchers",
    "Attacker confirms": "the attackers' own claim",
    "Media-based attribution": "media reports",
    "Attribution by third-party": "a third party",
    "Contested attribution": "a contested attribution",
}
DOMESTIC_ACTION = "Domestic legal action"
TYPE_LEVELS = {
    "Political statement / report (e.g., on government / state agency websites)": (
        "official"
    ),
    "Political statement/report and indictment / sanctions": "official",
    "Statement in media report and indictment / sanctions": "official",
    DOMESTIC_ACTION: "by subtype",
    "Technical report (e.g., by IT-companies, Citizen Lab, EFF)": "by basis",
    (
        "Direct statement in media report (e.g., Reuters article cites the "
        "attribution statements by a person) / self-attribution via social media"
    ): "by basis",
    (
        "Self-attribution in the course of the attack (e.g., via defacement "
        "statements on websites)"
    ): "by basis",
    (
        "Anonymous statement in media report (e.g., Reuters article cites the "
        "attribution statements of unnamed officials, or persons with knowledge "
        "into the matter etc.)"
    ): "by basis",
    "Attribution given, type unclear": "by basis",
    (
        "Media report (e.g., Reuters makes an attribution statement, without "
        "naming further sources)"
    ): "by basis",
    NOT_AVAILABLE: "by basis",
    "Statement in media report and political statement/technical report": "by basis",
}
SUBTYPE_STATE_BODY = {
    NOT_AVAILABLE: True,
    "Indictment": True,
    "Sanctions": True,
    "Arrests": True,
    "Lawsuit (by private actors)": False,
    "Hearings": False,
}
SETTLED_LABELS = frozenset({"True", "False", ""})
OFFICIAL_ACTORS = {
    # Values that name a person: the office, never the name.
    "Annalena Baerbock (Foreign Minister of Germany)": "Foreign Minister of Germany",
    "Arne Schönbohm (Head of BSI; Germany)": "Head of BSI, Germany",
    "Donald Tusk (Prime Minister, Poland)": "Prime Minister, Poland",
    "Edi Rama (Prime Minister, ALB)": "Prime Minister, Albania",
    "Janusz Cieszyński (Secretary of State, Government Plenipotentiary for Cyber Security)": "Secretary of State, Government Plenipotentiary for Cyber Security",
    "Marek Vala (National Cyber and Information Security Agency, Czech Republic)": "National Cyber and Information Security Agency, Czech Republic",
    "Vit Rakusan (Minister of the Interior, Czech Republic)": "Minister of the Interior, Czech Republic",
    # Bodies: the value as recorded.
    "Agencija za Nacionalnu Bezbjednost (ANB)": "Agencija za Nacionalnu Bezbjednost (ANB)",
    "CERT Polska": "CERT Polska",
    "Canadian Centre for Cyber Security (CCCS)": "Canadian Centre for Cyber Security (CCCS)",
    "Cybersecurity and Infrastructure Security Agency (CISA)": "Cybersecurity and Infrastructure Security Agency (CISA)",
    "Dutch General Intelligence and Security Service (AIVD)": "Dutch General Intelligence and Security Service (AIVD)",
    "Dutch Military Intelligence and Security Service (MIVD)": "Dutch Military Intelligence and Security Service (MIVD)",
    "Environmental Protection Agency (EPA)": "Environmental Protection Agency (EPA)",
    "Estonian Information System Authority (RIA)": "Estonian Information System Authority (RIA)",
    "Federal Bureau of Investigation (FBI)": "Federal Bureau of Investigation (FBI)",
    "Food and Drug Administration (FDA)": "Food and Drug Administration (FDA)",
    "High Representative of the Union for Foreign Affairs and Security Policy (HR/VP)": "High Representative of the Union for Foreign Affairs and Security Policy (HR/VP)",
    "Military Counterintelligence Service of Poland": "Military Counterintelligence Service of Poland",
    "Ministry of Defense": "Ministry of Defense",
    "Multi-State Information Sharing and Analysis Center (MS-ISAC)": "Multi-State Information Sharing and Analysis Center (MS-ISAC)",
    "National Cryptologic Center": "National Cryptologic Center",
    "National Security Agency (NSA)": "National Security Agency (NSA)",
    "National Security Authority (NSM; NOR)": "National Security Authority (NSM; NOR)",
    "Romanian Intelligence Service (SRI)": "Romanian Intelligence Service (SRI)",
    "Swedish Security Service (SÄPO)": "Swedish Security Service (SÄPO)",
    "United Kingdom’s National Cyber Security Centre (NCSC)": "United Kingdom’s National Cyber Security Centre (NCSC)",
    "United States Department of Agriculture (USDA)": "United States Department of Agriculture (USDA)",
    "United States Department of Energy (DOE)": "United States Department of Energy (DOE)",
    "United States District Court for the District of Maryland": "United States District Court for the District of Maryland",
}


class Attribution(NamedTuple):
    """The attribution values of one incident.

    `initiators` are the raw `initiator_name` values of the rows that give the
    level, each once: they stay in the private clean table, and the build
    replaces them with group names (see `canonical_names`).
    """

    level: str
    actors: list[str]
    attributed_by: str
    initiators: list[str]


def row_states(row: pd.Series) -> list[str]:
    """The states of `initiator_alpha_2` of a row (joined by a comma and a space).

    Raises:
        UserError: A token is neither an ISO code, `XK`, nor a known label.
    """
    states = []
    for token in row["initiator_alpha_2"].split(", "):
        if token in NON_STATE_TOKENS:
            continue
        if not is_state_code(token):
            raise UserError(f"Unknown initiator_alpha_2 token: {token!r}")
        states.append(token)
    return states


def check_row(row: pd.Series) -> None:
    """Stop on a label of an attribution row that the module does not map.

    Raises:
        UserError: The basis, type, subtype or settled label, or a token of
            `initiator_alpha_2`, is unknown.
    """
    for column, known in (
        ("attribution_basis", BASIS_LEVELS),
        ("attribution_type", TYPE_LEVELS),
        ("attribution_subtype", SUBTYPE_STATE_BODY),
        ("settled_attribution", SETTLED_LABELS),
        ("initiator_category", INITIATOR_CATEGORIES),
        ("initiator_subcategory", INITIATOR_SUBCATEGORIES),
    ):
        if row[column] not in known:
            raise UserError(f"Unknown {column}: {row[column]!r}")
    row_states(row)


def row_level(row: pd.Series) -> str:
    """The level of one attribution row: official, assessed, claimed or none."""
    basis = row["attribution_basis"]
    if (
        row["initiator_category"] == "Not attributed"
        or not row_states(row)
        or basis == NOT_AVAILABLE
        or row["initiator_subcategory"] == SUGGESTED
    ):
        return "none"
    rule = TYPE_LEVELS[row["attribution_type"]]
    if (
        rule == "official"
        or (rule == "by subtype" and SUBTYPE_STATE_BODY[row["attribution_subtype"]])
        or BASIS_LEVELS[basis] == "official"
    ):
        return "official"
    return BASIS_LEVELS[basis]


def basis_words(rows: list[pd.Series], with_countries: bool) -> list[str]:
    """The words of each distinct basis of the rows, with the attributing countries."""
    texts = []
    for basis in sorted({row["attribution_basis"] for row in rows}):
        text = BASIS_WORDS[basis]
        countries = sorted(
            {
                row["attributing_country"]
                for row in rows
                if row["attribution_basis"] == basis
                and row["attributing_country"] != NOT_AVAILABLE
            }
        )
        if with_countries and countries:
            text += f" ({' / '.join(countries)})"
        texts.append(text)
    return texts


def official_texts(rows: list[pd.Series]) -> list[str]:
    """The offices of the `attributing_actor` values of official rows.

    Raises:
        UserError: A value is not in `OFFICIAL_ACTORS`. The message holds it.
    """
    values = {row["attributing_actor"] for row in rows} - {NOT_AVAILABLE}
    for value in values:
        if value not in OFFICIAL_ACTORS:
            raise UserError(
                f"Unknown attributing_actor of an official row: {value!r}: "
                "review it and add it to OFFICIAL_ACTORS"
            )
    return sorted({OFFICIAL_ACTORS[value] for value in values})


def attributed_by(level: str, rows: list[pd.Series]) -> str:
    """Who made the link, for the rows that give the level of the incident.

    Args:
        level: The level of the incident, not `none`.
        rows: The rows that have that level.

    Returns:
        The texts joined by " | ", then the note on the country of origin
        when a row needs it, then `SUFFIX`.
    """
    texts = official_texts(rows) if level == "official" else []
    if not texts:
        texts = basis_words(rows, with_countries=level == "official")
    who = " | ".join(texts)
    if any(
        row["initiator_category"] in ORIGIN_CATEGORIES
        or row["initiator_subcategory"] in ORIGIN_SUBCATEGORIES
        for row in rows
    ):
        who += f", {ORIGIN_NOTE}"
    return f"{who}, {SUFFIX}"


def incident_attribution(rows: pd.DataFrame) -> Attribution:
    """The level, the actors and `attributed_by` of one incident.

    The rows that give the level are the settled rows among the rows that
    `excluded_rows` keeps, other than hack-for-hire rows; when none is
    settled, all of them. The level is the strongest of their levels, in the
    order of `LEVELS`. `actors` and `attributed_by` come from the rows that
    have that level; both are empty when it is `none`.

    Args:
        rows: The attribution rows of the incident (may be empty).

    Raises:
        UserError: A row has an unknown label or token, or an official row
            has an `attributing_actor` value that `OFFICIAL_ACTORS` lacks.
    """
    records = [row for _, row in rows.iterrows()]
    for row in records:
        check_row(row)
    candidates = [
        row
        for row, out in zip(records, excluded_rows(rows), strict=True)
        if not out and row["initiator_subcategory"] != FOR_HIRE
    ]
    settled = [row for row in candidates if row["settled_attribution"] == "True"]
    chosen = settled or candidates
    levels = [row_level(row) for row in chosen]
    level = min(levels, key=LEVELS.index, default="none")
    if level == "none":
        return Attribution("none", [], "", [])
    given = [row for row, own in zip(chosen, levels, strict=True) if own == level]
    actors = sorted({state for row in given for state in row_states(row)})
    names = dict.fromkeys(
        name for row in given if (name := row["initiator_name"].strip())
    )
    return Attribution(level, actors, attributed_by(level, given), list(names))


RAW_SEPARATOR = "\n"
PARENT_GROUP = re.compile(r"\s<\s")
FINAL_PARENTHESIS = re.compile(r"\s\((?:[^()]|\([^()]*\))*\)$")
ALIAS_SEPARATORS = re.compile(r"/|\sfka\s")


def name_parts(raw: str) -> list[str]:
    """The names inside one raw `initiator_name`.

    The parent group (after the sign "<") and a final parenthesis that follows
    a space (a unit, an agency or a person) are dropped, so `NoName057(16)`
    keeps its own. The rest is split on "/" and on the word "fka", and each
    part loses the spaces at its ends, non-breaking spaces included.
    """
    head = PARENT_GROUP.split(raw)[0].strip()
    head = FINAL_PARENTHESIS.sub("", head)
    parts = (part.strip() for part in ALIAS_SEPARATORS.split(head))
    return [part for part in parts if part]


def canonical_names(raw: str, lookup: actors.Lookup) -> str:
    """The group names of the raw initiator names of one incident.

    A part that two groups carry is skipped, as `actors.Lookup.resolve` does.
    A name resolves to a group only when the other parts give exactly one
    group. A name with no group, or with several, gives nothing: the raw name
    is never kept, because it can name a person.

    Args:
        raw: The names joined by `RAW_SEPARATOR` (may be empty).
        lookup: The threat-group lookup.

    Returns:
        The canonical names, each once, sorted and joined by "; ".
    """
    found: set[str] = set()
    for name in filter(None, raw.split(RAW_SEPARATOR)):
        groups = {
            group
            for part in name_parts(name)
            if len(lookup.groups(part)) == 1
            for group in lookup.groups(part)
        }
        if len(groups) == 1:
            found |= groups
    return "; ".join(sorted(found))


SOURCE = "eurepoc"
DOI_URL = "https://doi.org/10.5281/zenodo.14965395"
CATEGORY_BY_TYPE = {
    "Disruption": "service_disruption",
    "Data theft": "data_theft_or_leak",
    "Data theft & Doxing": "data_theft_or_leak",
    "Hijacking with Misuse": "intrusion",
    "Hijacking without Misuse": "intrusion",
}
CATEGORY_ORDER = ("service_disruption", "data_theft_or_leak", "intrusion")
NO_CATEGORY_TYPES = frozenset({"Ransomware", NOT_AVAILABLE})


def incident_category(incident_id: str, types: str) -> str | None:
    """The category of an incident from its `incident_type` cell.

    The types are joined by `;`. The first of `service_disruption`,
    `data_theft_or_leak` and `intrusion` that one type gives wins: one
    category for each row, the most visible effect on the target first.
    `Ransomware` gives none, because the codebook codes it with other types.

    Args:
        incident_id: For the message.
        types: The `incident_type` cell.

    Returns:
        The category, or None when the only type is `Not available`.

    Raises:
        UserError: A type is unknown, or the types give no category and are
            not only `Not available` (for example `Ransomware` alone). The
            message holds the incident id and the types.
    """
    labels = types.split(";")
    unknown = sorted(set(labels) - set(CATEGORY_BY_TYPE) - NO_CATEGORY_TYPES)
    if unknown:
        raise UserError(f"Incident {incident_id}: unknown incident_type {unknown}")
    found = {CATEGORY_BY_TYPE[label] for label in labels if label in CATEGORY_BY_TYPE}
    for category in CATEGORY_ORDER:
        if category in found:
            return category
    if set(labels) == {NOT_AVAILABLE}:
        return None
    raise UserError(
        f"Incident {incident_id}: the incident_type {types!r} gives no category"
    )


def date_precision(day: date) -> str:
    """`year` for 1 January, `month` for the 1st of another month, else `day`.

    The data sets an unknown day or month to the 1st and does not export the
    resolution of the date.
    """
    if day.day != 1:
        return "day"
    return "year" if day.month == 1 else "month"


def end_date(incident_id: str, text: str, start: date) -> str:
    """The end date as `YYYY-MM-DD`, or empty when it is not after the start.

    Raises:
        UserError: The text is neither `Not available` nor `dd.mm.yyyy`.
    """
    if text == NOT_AVAILABLE:
        return ""
    try:
        end = datetime.strptime(text, "%d.%m.%Y").date()
    except ValueError:
        raise UserError(
            f"Incident {incident_id}: unreadable end_date {text!r}"
        ) from None
    return end.isoformat() if end > start else ""


def first_link(cell: str) -> str:
    """The first link of `source_url` (joined by `;`), or the dataset page."""
    link = cell.split(";")[0].strip()
    return link if link.startswith(("http://", "https://")) else DOI_URL


def event_row(
    incident: pd.Series, category: str, attribution: Attribution
) -> dict[str, Any]:
    """The event row of one kept incident."""
    incident_id = incident["incident_id"]
    pairs = split_receivers(
        incident["receiver_country_alpha_2_code"],
        incident["receiver_country"],
        incident_id,
    )
    european = [
        (code, name)
        for code, name in pairs
        if code in EUROPEAN_STATES or code in REGION_CODES
    ]
    countries = list(dict.fromkeys(c for c, _ in european if c in EUROPEAN_STATES))
    start = datetime.strptime(incident["start_date"], "%d.%m.%Y").date()
    return {
        "event_id": f"eurepoc:{incident_id}",
        "source": SOURCE,
        "date": start.isoformat(),
        "end_date": end_date(incident_id, incident["end_date"], start),
        "date_precision": date_precision(start),
        "countries": ";".join(countries),
        "place": "; ".join(dict.fromkeys(name for _, name in european)),
        "lat": float("nan"),
        "lon": float("nan"),
        "geo_precision": "country" if countries else "region",
        "domain": "cyber",
        "category": category,
        "subcategory": incident["incident_type"],
        "title": incident["name"].strip(),
        "event_status": "confirmed",
        "drone_presence": None,
        "actors": ";".join(attribution.actors),
        "actor_name": RAW_SEPARATOR.join(attribution.initiators) or None,
        "attribution": attribution.level,
        "attributed_by": attribution.attributed_by,
        "url": first_link(incident["source_url"]),
    }


def normalize(files: Mapping[str, bytes]) -> pd.DataFrame:
    """Map the stored CSV files to the unified schema.

    Reads nothing but `files`: no network. The rows are the incidents that
    `select_incidents` keeps, except those with no incident type but
    `Not available`: they are dropped and counted in the log.

    Args:
        files: The bytes of the payloads, by name: `GLOBAL_NAME` and
            `ATTRIBUTION_NAME`.

    Returns:
        One row per incident, with exactly the columns of
        `tracker.schema.COLUMNS`.

    Raises:
        KeyError: A file or a column is missing.
        UserError: See `select_incidents`, `incident_attribution`,
            `incident_category` and `end_date`.
    """
    incidents = select_incidents(files).incidents
    attributions = read_csv(files[ATTRIBUTION_NAME])
    by_incident = dict(tuple(attributions.groupby("incident_id")))
    empty = attributions.iloc[0:0]
    rows = []
    for _, incident in incidents.iterrows():
        incident_id = incident["incident_id"]
        category = incident_category(incident_id, incident["incident_type"])
        if category is None:
            continue
        attribution = incident_attribution(by_incident.get(incident_id, empty))
        rows.append(event_row(incident, category, attribution))
    logger.info(
        "eurepoc: %d incidents dropped, the only incident type is %s",
        len(incidents) - len(rows),
        NOT_AVAILABLE,
    )
    return pd.DataFrame(rows, columns=COLUMNS)


def updated_by_source(files: Mapping[str, bytes]) -> str | None:
    """The `created` time of the stored record answer, in UTC with seconds.

    Zenodo does not change the files of a published version, and `updated`
    also changes on an edit of the metadata, so `created` is the date of the
    data.

    Args:
        files: The bytes of the payloads, by name.

    Returns:
        The time as UTC text with seconds and a `Z`, or None when the record
        answer is not stored.
    """
    if RECORD_NAME not in files:
        return None
    created = parse_time(json.loads(files[RECORD_NAME])["created"])
    return created.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
