"""The measured counts of the Data and method page: which line shows for which sources."""

import pytest

from app import data_limits
from tracker.sources import SOURCES

ALL_ITEMS = [
    *data_limits.ROW_ITEMS,
    *data_limits.TWICE_ITEMS,
    data_limits.FILTERS_TOTAL,
    *data_limits.CODING_ITEMS,
    *data_limits.FILTER_ITEMS,
    data_limits.LEFT_OUT_TOTAL,
    *data_limits.LEIDEN_ITEMS,
    *data_limits.STANFORD_ITEMS,
    *data_limits.EUVSDISINFO_ITEMS,
]
ROWS_OF = {
    "eodi": "EODI",
    "leiden": "Leiden",
    "eurepoc": "EuRepoC",
    "cedb": "CEDB",
    "stanford": "GNSS interference",
    "euvsdisinfo": "EUvsDisinfo",
}


@pytest.mark.parametrize("missing", list(ROWS_OF))
def test_no_line_names_a_source_that_has_no_published_rows(missing):
    listed = [name for name in SOURCES if name != missing]

    texts = data_limits.shown(ALL_ITEMS, listed)
    table = data_limits.steps_table(listed)

    assert texts
    assert not [text for text in texts if ROWS_OF[missing] in text]
    assert SOURCES[missing].short_name not in set(table["Source"])


def test_each_line_shows_when_every_source_has_published_rows():
    listed = list(SOURCES)

    assert len(data_limits.shown(ALL_ITEMS, listed)) == len(ALL_ITEMS)
    assert len(data_limits.steps_table(listed)) == len(data_limits.STEPS)
    assert data_limits.steps_table([]).empty


@pytest.mark.parametrize(
    ("sources", "listed", "expected"),
    [
        (("cedb", "eurepoc"), ["eodi", "cedb", "eurepoc"], True),
        (("cedb", "eurepoc"), ["eodi", "cedb"], False),
        ((), [], True),
    ],
)
def test_all_listed_needs_every_source_of_the_list(sources, listed, expected):
    assert data_limits.all_listed(sources, listed) is expected
