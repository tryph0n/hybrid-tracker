"""Palettes and country names of the dashboard, with no Streamlit."""

import pytest

from tracker.display.labels import (
    DARK_PALETTE,
    DOMAIN_LABELS,
    DRONE_PRESENCE_LABELS,
    LIGHT_PALETTE,
    NEUTRAL,
    country_name,
    translated,
)
from tracker.schema import DOMAINS, DRONE_PRESENCES

PALETTES = [
    pytest.param(LIGHT_PALETTE, id="light"),
    pytest.param(DARK_PALETTE, id="dark"),
]


@pytest.mark.parametrize("palette", PALETTES)
def test_each_domain_has_a_colour_in_each_palette(palette):
    assert [domain for domain in DOMAINS if domain not in palette] == []


@pytest.mark.parametrize("palette", PALETTES)
def test_other_has_the_neutral_grey_in_each_palette(palette):
    assert palette["other"] == NEUTRAL


@pytest.mark.parametrize(
    ("code", "name"),
    [
        pytest.param("MD", "Moldova", id="common-name"),
        pytest.param("FR", "France", id="no-common-name-falls-back-to-name"),
        pytest.param("XK", "Kosovo", id="code-pycountry-does-not-know"),
        pytest.param("ZZ", "ZZ", id="unknown-code-gives-the-code"),
    ],
)
def test_country_name(code, name):
    assert country_name(code) == name


def test_labels_come_out_in_the_language_of_the_session_in_one_process(
    labels_catalogue, language
):
    language("fr")
    assert translated(DOMAIN_LABELS)["air"] == "Aerien"
    language("en")
    assert translated(DOMAIN_LABELS)["air"] == "Air"


def test_each_drone_presence_of_the_schema_has_a_label():
    assert set(DRONE_PRESENCE_LABELS) == set(DRONE_PRESENCES)
