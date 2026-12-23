"""The credit entries that the Credits page draws, from the registry."""

import pytest

from tracker.display.credits import credits_of
from tracker.display.labels import SHOWN_NAMES
from tracker.sources import APP_DATASETS, REFERENCES, SOURCES


def test_each_listed_source_then_reference_dataset_then_app_dataset_has_one_entry():
    entries = credits_of(
        ["leiden", "eodi"], SOURCES, SHOWN_NAMES, REFERENCES, APP_DATASETS
    )

    assert [entry.title for entry in entries] == [
        "Leiden — Russian Operations Against Europe Dataset, 2022-2025",
        "EODI — European Observatory of Drone Incidents",
        "GeoNames populated places (cities500)",
        "MISP galaxy, threat-actor cluster",
        "World Bank, World Development Indicators, Population, total (SP.POP.TOTL)",
    ]


@pytest.mark.parametrize("field", ["title", "homepage", "licence", "citation"])
def test_no_entry_of_the_registry_has_an_empty_field(field):
    entries = credits_of(list(SOURCES), SOURCES, SHOWN_NAMES, REFERENCES, APP_DATASETS)

    assert len(entries) == len(SOURCES) + len(REFERENCES) + len(APP_DATASETS)
    assert [entry.title for entry in entries if not getattr(entry, field)] == []


def test_only_a_reference_or_app_dataset_links_to_its_licence_text():
    entries = credits_of(["eodi"], SOURCES, SHOWN_NAMES, REFERENCES, APP_DATASETS)

    assert [entry.licence_url for entry in entries] == [
        None,
        "https://creativecommons.org/licenses/by/4.0/",
        "https://creativecommons.org/publicdomain/zero/1.0/",
        "https://creativecommons.org/licenses/by/4.0/",
    ]
