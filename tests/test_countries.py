import pytest

from tracker.countries import country_code, is_country_code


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
        pytest.param("Kosovo", "XK", id="extra-name-pycountry-lacks"),
        pytest.param("The Netherlands", "NL", id="extra-name-variant"),
        pytest.param("the netherlands", "NL", id="extra-name-letter-case"),
        pytest.param("Ruritania", None, id="no-country"),
        pytest.param(" Germany", None, id="leading-space"),
        pytest.param(None, None, id="not-text"),
    ],
)
def test_country_code_matches_a_name_only(label, code):
    assert country_code(label) == code


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("DE", True, id="iso-code"),
        pytest.param("XK", True, id="kosovo"),
        pytest.param("ZZ", False, id="unknown-upper-case"),
        pytest.param("de", False, id="lower-case"),
        pytest.param("Germany", False, id="name"),
    ],
)
def test_is_country_code_takes_iso_codes_and_xk_in_upper_case(text, expected):
    assert is_country_code(text) is expected
