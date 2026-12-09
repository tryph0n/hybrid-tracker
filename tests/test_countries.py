import pytest

from tracker.sources.countries import country_code


@pytest.mark.parametrize(
    ("label", "code"),
    [
        pytest.param("Germany", "DE", id="name"),
        pytest.param("Federal Republic of Germany", "DE", id="official-name"),
        pytest.param("Moldova", "MD", id="common-name"),
        pytest.param("germany", "DE", id="letter-case-ignored"),
        pytest.param("AU", None, id="alpha-2-code"),
        pytest.param("DEU", None, id="alpha-3-code"),
        pytest.param("276", None, id="numeric-code"),
        pytest.param("Ruritania", None, id="no-country"),
        pytest.param(" Germany", None, id="leading-space"),
        pytest.param(None, None, id="not-text"),
    ],
)
def test_country_code_matches_a_name_only(label, code):
    assert country_code(label) == code
