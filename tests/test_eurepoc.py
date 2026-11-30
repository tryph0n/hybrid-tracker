"""The EuRepoC adapter on recorded record answers and hand-written rows."""

import hashlib
import json
from copy import deepcopy

import pandas as pd
import pytest
from conftest import FIXTURES

from tracker import eurepoc
from tracker.errors import UserError

NEWER = 23000000
CONTENT = {
    "eurepoc_global_dataset_1_3.csv": b"global rows",
    "eurepoc_attribution_dataset_1.3.csv": b"attribution rows",
}


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def record() -> dict:
    """The recorded 1.3.2 answer, with the md5 of the fake file contents."""
    answer = load("eurepoc_record.json")
    for entry in answer["files"]:
        if entry["key"] in CONTENT:
            entry["checksum"] = "md5:" + hashlib.md5(CONTENT[entry["key"]]).hexdigest()
    return answer


def serve(monkeypatch, answer: dict, latest: int, search: dict) -> None:
    served = {
        eurepoc.RECORD_URL: json.dumps(answer).encode(),
        answer["links"]["latest"]: json.dumps({"id": latest}).encode(),
        eurepoc.SEARCH_URL: json.dumps(search).encode(),
    }
    for name, content in CONTENT.items():
        url = eurepoc.FILE_URL.format(record=eurepoc.RECORD_ID, name=name)
        served[url] = content
    monkeypatch.setattr(eurepoc, "get_bytes", served.__getitem__)


def tampered(**changes):
    answer = record()
    metadata = answer["metadata"]
    if "licence" in changes:
        metadata["license"]["id"] = changes["licence"]
    if "version" in changes:
        metadata["version"] = changes["version"]
    if "md5" in changes:
        for entry in answer["files"]:
            if entry["key"] == "eurepoc_global_dataset_1_3.csv":
                entry["checksum"] = "md5:" + "0" * 32
    return answer


def newer_search() -> dict:
    search = deepcopy(load("eurepoc_search.json"))
    search["hits"]["hits"].append(
        {
            "id": NEWER,
            "created": "2026-01-01T00:00:00+00:00",
            "metadata": {"title": eurepoc.TITLE},
        }
    )
    return search


@pytest.mark.parametrize(
    ("answer", "latest", "search", "record_id"),
    [
        (tampered(licence="cc-by-4.0"), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
        (tampered(version="1.4.0"), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
        (tampered(), NEWER, None, NEWER),
        (tampered(), eurepoc.RECORD_ID, newer_search(), NEWER),
        (tampered(md5=True), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
    ],
    ids=["licence", "version", "latest", "title-search", "md5"],
)
def test_extract_stops_and_names_the_record(
    monkeypatch, answer, latest, search, record_id
):
    serve(monkeypatch, answer, latest, search or load("eurepoc_search.json"))
    with pytest.raises(UserError, match=str(record_id)):
        eurepoc.extract()


def test_extract_returns_the_two_csv_files_and_the_record_answer(monkeypatch):
    serve(monkeypatch, record(), eurepoc.RECORD_ID, load("eurepoc_search.json"))
    payloads = eurepoc.extract()
    assert {payload.name: payload.content for payload in payloads} == {
        eurepoc.GLOBAL_NAME: CONTENT["eurepoc_global_dataset_1_3.csv"],
        eurepoc.ATTRIBUTION_NAME: CONTENT["eurepoc_attribution_dataset_1.3.csv"],
        eurepoc.RECORD_NAME: json.dumps(record()).encode(),
    }
    assert {payload.source for payload in payloads} == {"eurepoc"}


GLOBAL_COLUMNS = [
    "incident_id",
    "start_date",
    "receiver_country_alpha_2_code",
    "receiver_country",
]
ATTRIBUTION_COLUMNS = [
    "incident_id",
    "initiator_alpha_2",
    "initiator_category",
    "initiator_subcategory",
]
STATE = ("RU", "State", "Not available")
CRIMINAL = ("RU", "Non-state-group", "Criminal(s)")
HIRE = ("RU", "Non-state-group", eurepoc.FOR_HIRE)


def files(incidents: list[tuple], attributions: list[tuple]) -> dict[str, bytes]:
    """Write rows as the two CSV files: incident `i` is the row `i` of `incidents`."""
    rows = pd.DataFrame(
        [(str(i), *row) for i, row in enumerate(incidents)], columns=GLOBAL_COLUMNS
    )
    attributed = pd.DataFrame(
        [(str(i), *row) for i, group in attributions for row in group],
        columns=ATTRIBUTION_COLUMNS,
    )
    return {
        eurepoc.GLOBAL_NAME: rows.to_csv(index=False).encode(),
        eurepoc.ATTRIBUTION_NAME: attributed.to_csv(index=False).encode(),
    }


def selected(start, codes, attributions, names=None):
    names = names or ";".join("name" for _ in codes.split(";"))
    return eurepoc.select_incidents(
        files(
            [(start, codes, names)], [(0, group) for group in [attributions] if group]
        )
    )


@pytest.mark.parametrize(
    ("start", "codes", "attributions", "reason"),
    [
        ("01.01.2022", "FR", [STATE], None),
        ("15.03.2023", "DE", [STATE], None),
        ("01.06.2023", "NATO", [STATE], None),
        ("01.06.2023", "FR", [], None),
        ("01.06.2023", "FR", [HIRE, STATE], None),
        ("01.06.2023", "FR", [CRIMINAL, STATE], None),
        ("01.06.2023", "US;DE", [STATE], None),
        ("31.12.2021", "FR", [STATE], "out_of_scope"),
        ("01.06.2023", "EASTEU", [STATE], "out_of_scope"),
        ("01.06.2023", "US", [STATE], "out_of_scope"),
        ("Not available", "FR", [], "no_start_date"),
        ("01.06.2023", "FR", [CRIMINAL], "every_initiator_excluded"),
        ("01.06.2023", "FR", [HIRE], "every_initiator_excluded"),
        ("01.06.2023", "FR", [HIRE, CRIMINAL], "every_initiator_excluded"),
    ],
    ids=[
        "limit-day",
        "later-date",
        "region-only",
        "no-attribution",
        "hire-with-state",
        "criminal-with-state",
        "mixed-countries",
        "day-before",
        "eastern-europe",
        "no-european-code",
        "no-start-date",
        "criminal",
        "hire-alone",
        "hire-and-criminal",
    ],
)
def test_scope_rule(start, codes, attributions, reason):
    result = selected(start, codes, attributions)
    assert len(result.incidents) == (reason is None)
    if reason in {"no_start_date", "every_initiator_excluded"}:
        assert result.counts[reason] == 1


def test_the_counts_split_the_incidents_by_reason():
    incidents = [
        ("01.06.2023", "FR", "France"),
        ("01.06.2023", "NATO", "NATO"),
        ("01.06.2023", "DE", "Germany"),
        ("Not available", "FR", "France"),
        ("01.06.2021", "FR", "France"),
    ]
    result = eurepoc.select_incidents(files(incidents, [(2, [CRIMINAL])]))
    assert result.counts == {
        "no_start_date": 1,
        "in_scope": 3,
        "with_country": 2,
        "region_only": 1,
        "every_initiator_excluded": 1,
        "kept": 2,
    }
    assert list(result.incidents["incident_id"]) == ["0", "1"]


@pytest.mark.parametrize(
    ("receivers", "attribution", "message"),
    [
        (("FR", "France"), None, None),
        (("ZZ", "Nowhere"), None, "unknown receiver code"),
        (("FR;DE;IT", "France;Germany"), None, "3 receiver codes for 2 names"),
        (("FR;DE", "France"), None, "2 receiver codes for 1 names"),
        (("FR", "France"), ("RU", "Hunter", "Not available"), "initiator_category"),
        (("FR", "France"), ("RU", "State", "Plumber(s)"), "initiator_subcategory"),
    ],
    ids=[
        "known",
        "unknown-code",
        "more-codes",
        "more-names",
        "unknown-category",
        "unknown-subcategory",
    ],
)
def test_unknown_input_stops_the_ingest(receivers, attribution, message):
    row = ("01.06.2023", *receivers)
    stored = files([row], [(0, [attribution])] if attribution else [])
    if message is None:
        assert len(eurepoc.select_incidents(stored).incidents) == 1
    else:
        with pytest.raises(UserError, match=message):
            eurepoc.select_incidents(stored)


def test_cells_stay_strings_and_na_is_namibia():
    cells = ["NA", "Not available", "Unknown", "Not attributed", "#N/A", ""]
    content = ("a\n" + "\n".join(f'"{cell}"' for cell in cells) + "\n").encode()
    assert eurepoc.read_csv(content)["a"].tolist() == cells
