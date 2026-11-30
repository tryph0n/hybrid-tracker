"""The EuRepoC adapter on recorded record answers and hand-written rows."""

import hashlib
import json
from copy import deepcopy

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
