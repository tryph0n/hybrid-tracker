"""CEDB in the de-duplication record (docs/decisions/0004-deduplication.md).

The labelled pairs of `tests/fixtures/dedup_pairs_cedb.csv` hold no row: a CEDB
row has the title of the source, so the fixture has the columns of
`dedup_pairs.csv` only. The tests do not look the identifiers up in the
published data: the daily data run runs the tests, and an upstream change must
not block it.
"""

import csv
import re

import pandas as pd
import pytest
from conftest import FIXTURES

from tracker import dedup
from tracker.sources import SOURCES

ORDER = list(SOURCES)


def read_pairs() -> list[dict[str, str]]:
    with open(FIXTURES / "dedup_pairs_cedb.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def row(event_id: str, source: str, **values: object) -> dict[str, object]:
    """A row of a source with country precision and no coordinates."""
    return {
        "event_id": event_id,
        "source": source,
        "date": "2024-02-19",
        "end_date": None,
        "date_precision": "day",
        "countries": "GB",
        "place": "United Kingdom",
        "lat": None,
        "lon": None,
        "geo_precision": "country",
        "title": "DDoS attack on the website of a university",
    } | values


def test_the_cedb_sample_is_20_labelled_pairs_of_a_eurepoc_and_a_cedb_row():
    pairs = read_pairs()
    with open(FIXTURES / "dedup_pairs_cedb.csv", newline="", encoding="utf-8") as f:
        header = next(csv.reader(f))

    assert header == ["event_id_a", "event_id_b", "label", "note"]
    assert len(pairs) == 20
    assert len({row["event_id_b"] for row in pairs}) == 20
    for pair in pairs:
        assert re.fullmatch(r"eurepoc:\d+", pair["event_id_a"]), pair
        assert re.fullmatch(r"cedb:[A-Za-z0-9]{16}", pair["event_id_b"]), pair
        assert pair["label"] in {"match", "no_match", "unsure"}, pair
        assert pair["note"].strip(), pair
        assert pair["note"].startswith("Unsure") or pair["label"] != "unsure", pair
    assert {pair["label"] for pair in pairs} >= {"match", "no_match"}


def test_the_source_order_puts_cedb_after_eurepoc_after_leiden_after_eodi():
    positions = [
        ORDER.index(source) for source in ("eodi", "leiden", "eurepoc", "cedb")
    ]

    assert positions == sorted(positions)


def test_a_cedb_row_joined_by_a_merge_leaves_the_cluster_id_of_the_other_rows():
    old = pd.DataFrame([row("eodi:1", "eodi"), row("eurepoc:1", "eurepoc")])
    new = pd.concat([old, pd.DataFrame([row("cedb:1", "cedb")])], ignore_index=True)
    merge = [("eodi:1", "eurepoc:1")]

    before = dedup.assign_clusters(old, ORDER, merges=merge)
    after = dedup.assign_clusters(new, ORDER, merges=[*merge, ("eurepoc:1", "cedb:1")])

    assert before["cluster_id"].tolist() == ["eodi:1", "eodi:1"]
    assert after["cluster_id"].tolist() == ["eodi:1", "eodi:1", "eodi:1"]


@pytest.mark.parametrize("title", ["DDoS attack on the website of a university", "x"])
def test_the_rule_never_joins_two_rows_of_country_precision_and_no_coordinates(title):
    rows = pd.DataFrame(
        [row("eurepoc:1", "eurepoc", title=title), row("cedb:1", "cedb", title=title)]
    )

    result = dedup.assign_clusters(rows, ORDER)

    assert dedup.matched_pairs(rows) == []
    assert result["n_sources"].tolist() == [1, 1]
