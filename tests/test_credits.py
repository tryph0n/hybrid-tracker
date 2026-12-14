"""The credit entries that the Credits page draws, from the registry."""

import pytest

from tracker.display.credits import credits_of
from tracker.sources import REFERENCES, SOURCES


def test_each_listed_source_then_each_reference_dataset_has_one_entry():
    entries = credits_of(["leiden", "eodi"], SOURCES, REFERENCES)

    assert [entry.title for entry in entries] == [
        "Leiden — Russian Operations Against Europe Dataset, 2022-2025",
        "EODI — European Observatory of Drone Incidents",
        "GeoNames populated places (cities500)",
        "MISP galaxy, threat-actor cluster",
    ]


def test_a_source_that_is_not_listed_has_no_entry():
    entries = credits_of(["eodi"], SOURCES, REFERENCES)

    assert all(SOURCES["leiden"].citation != entry.citation for entry in entries)


@pytest.mark.parametrize("field", ["title", "homepage", "licence", "citation"])
def test_no_entry_of_the_registry_has_an_empty_field(field):
    entries = credits_of(list(SOURCES), SOURCES, REFERENCES)

    assert len(entries) == len(SOURCES) + len(REFERENCES)
    assert [entry.title for entry in entries if not getattr(entry, field)] == []


def test_only_a_reference_dataset_links_to_its_licence_text():
    entries = credits_of(["eodi"], SOURCES, REFERENCES)

    assert [entry.licence_url for entry in entries] == [
        None,
        "https://creativecommons.org/licenses/by/4.0/",
        "https://creativecommons.org/publicdomain/zero/1.0/",
    ]
