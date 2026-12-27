"""What the sections of the Data and method page share: when a text shows."""

import pytest

from app import data_sections


@pytest.mark.parametrize(
    ("sources", "listed", "expected"),
    [
        (("cedb", "eurepoc"), ["eodi", "cedb", "eurepoc"], True),
        (("cedb", "eurepoc"), ["eodi", "cedb"], False),
        ((), [], True),
    ],
)
def test_all_listed_needs_every_source_of_the_list(sources, listed, expected):
    assert data_sections.all_listed(sources, listed) is expected
