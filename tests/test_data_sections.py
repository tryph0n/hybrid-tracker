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


def test_a_key_that_is_not_in_the_registry_is_refused_and_named():
    with pytest.raises(ValueError, match="not a key of SOURCES: cebd$"):
        data_sections.all_listed(("cedb", "cebd"), ["eodi"])
