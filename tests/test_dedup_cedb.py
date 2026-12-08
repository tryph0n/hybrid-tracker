"""CEDB in the de-duplication record (docs/decisions/0004-deduplication.md).

The labelled pairs of `tests/fixtures/dedup_pairs_cedb.csv` hold no row: a CEDB
row has the title of the source, so the fixture has the columns of
`dedup_pairs.csv` only. The tests do not look the identifiers up in the
published data: the daily data run runs the tests, and an upstream change must
not block it.
"""

import csv
import re

from conftest import FIXTURES


def read_pairs() -> list[dict[str, str]]:
    with open(FIXTURES / "dedup_pairs_cedb.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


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
