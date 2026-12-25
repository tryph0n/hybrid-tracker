"""The format module: numbers, dates and country names in the page language."""

import datetime

import pytest

from tracker.display import formats, i18n
from tracker.display.labels import country_name

NNBSP = "\u202f"
NBSP = "\u00a0"
DAY = datetime.date(2025, 3, 3)


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        pytest.param(
            "en",
            ("1,009", "12.3%", "March 2025", "3 March 2025", "Czechia", ",", "."),
            id="en",
        ),
        pytest.param(
            "fr",
            (
                f"1{NNBSP}009",
                f"12,3{NBSP}%",
                "mars 2025",
                "3 mars 2025",
                "Tchéquie",
                NNBSP,
                ",",
            ),
            id="fr",
        ),
    ],
)
def test_the_module_writes_each_value_in_the_page_language(language, expected):
    with i18n.language_of(language):
        got = (
            formats.number(1009),
            formats.share(0.1234),
            formats.month_year(DAY),
            formats.day_month_year(DAY),
            formats.country_name("CZ"),
            formats.group_separator(),
            formats.decimal_mark(),
        )
    assert got == expected


def test_a_number_of_a_million_has_a_separator_for_each_group():
    with i18n.language_of("fr"):
        assert formats.number(1234567) == f"1{NNBSP}234{NNBSP}567"


def test_a_language_with_no_file_gets_the_english_marks():
    with i18n.language_of("xx"):
        assert formats.number(1009) == "1,009"
        assert formats.country_name("CZ") == "Czechia"


def test_a_code_that_the_file_does_not_name_gets_the_english_name():
    with i18n.language_of("fr"):
        assert formats.country_name("ZZ") == "ZZ"


def test_the_sort_key_ignores_accents_and_case():
    names = [
        "Suisse",
        "Finlande",
        "État de la Cité du Vatican",
        "Suède",
        "Estonie",
        "Zambie",
        "Égypte",
    ]
    assert sorted(names, key=formats.sort_key) == [
        "Égypte",
        "Estonie",
        "État de la Cité du Vatican",
        "Finlande",
        "Suède",
        "Suisse",
        "Zambie",
    ]


@pytest.mark.parametrize(
    ("lang", "names"),
    [
        pytest.param(
            "en", ["Czechia", "Russian Federation", "United Kingdom"], id="en"
        ),
        pytest.param("fr", ["Tchéquie", "Russie", "Royaume-Uni"], id="fr"),
    ],
)
def test_the_label_of_a_country_is_its_name_in_the_page_language(language, lang, names):
    language(lang)

    assert [country_name(code) for code in ("CZ", "RU", "GB")] == names


@pytest.mark.parametrize(
    ("language", "months", "days"),
    [
        pytest.param(
            "en",
            ("January", "Jan"),
            ("Sunday", "Sun"),
            id="en",
        ),
        pytest.param(
            "fr",
            ("janvier", "janv."),
            ("dimanche", "dim."),
            id="fr",
        ),
    ],
)
def test_the_names_list_twelve_months_from_january_and_seven_days_from_sunday(
    language, months, days
):
    with i18n.language_of(language):
        wide_months = formats.month_names()
        short_months = formats.month_names(abbreviated=True)
        wide_days = formats.day_names()
        short_days = formats.day_names(abbreviated=True)
    assert (len(wide_months), len(short_months)) == (12, 12)
    assert (len(wide_days), len(short_days)) == (7, 7)
    assert (wide_months[0], short_months[0]) == months
    assert (wide_days[0], short_days[0]) == days


@pytest.mark.parametrize(
    ("language", "count", "decimal"),
    [("en", "%,d", "50.45"), ("fr", f"%'{NNBSP},d", "50,45"), ("xx", "%,d", "50.45")],
)
def test_the_table_marks_follow_the_page_language(language, count, decimal):
    with i18n.language_of(language):
        assert formats.count_format() == count
        assert formats.decimal_text("50.45") == decimal
        assert formats.decimal_text("") == ""


@pytest.mark.parametrize(
    ("language", "day", "expected"),
    [
        ("fr", datetime.date(2025, 3, 1), "1er mars 2025"),
        ("fr", DAY, "3 mars 2025"),
        ("en", datetime.date(2025, 3, 1), "1 March 2025"),
    ],
    ids=["fr-first", "fr-other", "en-first"],
)
def test_the_first_day_of_a_month_is_1er_in_french_and_a_number_in_english(
    language, day, expected
):
    with i18n.language_of(language):
        assert formats.day_month_year(day) == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        pytest.param("en", "%{text:.1f}%", id="en"),
        pytest.param("fr", f"%{{text:.1f}}{NBSP}%", id="fr"),
    ],
)
def test_a_number_text_takes_the_percent_pattern_of_the_page_language(
    language, expected
):
    with i18n.language_of(language):
        assert formats.percent_text("%{text:.1f}") == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [("en", "Date: 2025-03-03"), ("fr", f"Date{NBSP}: 2025-03-03")],
)
def test_a_label_and_its_value_are_joined_in_the_form_of_the_page_language(
    language, expected
):
    with i18n.language_of(language):
        assert formats.join("Date", "2025-03-03") == expected
