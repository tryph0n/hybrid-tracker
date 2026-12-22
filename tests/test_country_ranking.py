"""The ranking of the European states by incidents."""

import pandas as pd
import pytest

from tracker.display.countries import country_ranking, top_countries
from tracker.schema import EUROPEAN_STATES

POPULATION = {
    "FR": 68_000_000,
    "DE": 80_000_000,
    "PL": 40_000_000,
    "EE": 1_000_000,
    "AD": 99_999,
    "MC": 100_000,
} | {
    code: 5_000_000
    for code in EUROPEAN_STATES - {"FR", "DE", "PL", "EE", "AD", "MC", "VA"}
}


def counts(**by_code: int) -> pd.DataFrame:
    return pd.DataFrame({"code": list(by_code), "events": list(by_code.values())})


NO_DOMAIN = pd.DataFrame({"code": [], "domain": [], "events": []})


def by_domain(*lines: tuple[str, str, int]) -> pd.DataFrame:
    return pd.DataFrame(lines, columns=["code", "domain", "events"])


def ranking(**by_code: int) -> pd.DataFrame:
    return country_ranking(counts(**by_code), POPULATION, NO_DOMAIN).set_index("code")


def test_every_state_of_the_list_has_a_row_with_no_incident_and_no_other_code():
    table = ranking(FR=3, RU=7, EU=9)

    assert set(table.index) == EUROPEAN_STATES
    assert len(table) == 43
    assert table.loc["DE", "events"] == 0
    assert table.loc["FR", "events"] == 3


def test_the_ranking_of_no_count_lists_the_43_states_at_rank_one_in_name_order():
    table = country_ranking(counts(), POPULATION, NO_DOMAIN)

    assert len(table) == 43
    assert set(table["rank"]) == {1}
    assert table["country"].tolist() == sorted(table["country"])


def test_equal_counts_share_one_rank_and_sit_in_country_name_order():
    table = country_ranking(counts(FR=5, DE=2, PL=2, EE=2, AD=1), POPULATION, NO_DOMAIN)

    top = table.head(5)
    assert top["code"].tolist() == ["FR", "EE", "DE", "PL", "AD"]
    assert top["rank"].tolist() == [1, 2, 2, 2, 5]
    assert set(table["rank"][5:]) == {6}


@pytest.mark.parametrize(
    ("code", "events", "rate"),
    [
        pytest.param("FR", 34, 0.5, id="per-million-of-the-reference-population"),
        pytest.param("MC", 1, 10.0, id="at-the-threshold"),
    ],
)
def test_the_rate_is_the_count_per_million_for_a_state_of_100000_people_or_more(
    code, events, rate
):
    table = ranking(**{code: events})

    assert table.loc[code, "rate"] == pytest.approx(rate)


@pytest.mark.parametrize(
    "code",
    [
        pytest.param("AD", id="one-person-under-the-threshold"),
        pytest.param("VA", id="no-population-figure"),
    ],
)
def test_a_state_under_100000_people_or_with_no_figure_has_no_rate_but_keeps_its_count(
    code,
):
    table = ranking(**{code: 4})

    assert pd.isna(table.loc[code, "rate"])
    assert table.loc[code, "events"] == 4


def test_the_population_column_holds_the_figure_and_nothing_for_the_holy_see():
    table = ranking()

    assert table.loc["AD", "population"] == 99_999
    assert pd.isna(table.loc["VA", "population"])


def test_the_main_domain_is_the_domain_with_the_most_incidents_and_its_number():
    table = country_ranking(
        counts(DE=5, FR=1),
        POPULATION,
        by_domain(
            ("DE", "Cyber", 4),
            ("DE", "Air", 1),
            ("DE", "Sabotage", 2),
            ("FR", "Air", 1),
        ),
    ).set_index("code")

    assert table.loc["DE", "main_domain"] == "Cyber (4)"
    assert table.loc["FR", "main_domain"] == "Air (1)"


def test_domains_with_the_same_highest_number_are_all_named_in_the_order_of_the_legends():
    table = country_ranking(
        counts(DE=7),
        POPULATION,
        by_domain(
            ("DE", "Cyber", 3),
            ("DE", "Sabotage", 3),
            ("DE", "Air", 3),
            ("DE", "Other", 1),
        ),
    ).set_index("code")

    assert table.loc["DE", "main_domain"] == "Air (3), Sabotage (3), Cyber (3)"


def test_a_state_with_no_incident_has_an_empty_main_domain_also_with_no_domain_count_at_all():
    with_counts = country_ranking(
        counts(DE=1), POPULATION, by_domain(("DE", "Air", 1))
    ).set_index("code")
    empty = ranking()

    assert with_counts.loc["FR", "main_domain"] == ""
    assert set(empty["main_domain"]) == {""}


def test_the_top_countries_are_the_first_ranked_states_with_an_incident_in_the_page_order():
    given = counts(FR=5, DE=2, PL=2, EE=2, AD=1, RU=9)
    ranked = country_ranking(given, POPULATION, NO_DOMAIN)

    top = top_countries(given, 4)

    assert top["code"].tolist() == ["FR", "EE", "DE", "PL"]
    assert top["code"].tolist() == ranked["code"].head(4).tolist()
    assert top["events"].tolist() == [5, 2, 2, 2]
    assert top["country"].tolist() == ranked["country"].head(4).tolist()


def test_the_top_countries_hold_no_state_without_an_incident_and_none_outside_the_list():
    top = top_countries(counts(FR=3, RU=7), 5)

    assert top["code"].tolist() == ["FR"]
    assert top_countries(counts(), 5).empty


def test_on_a_french_page_equal_counts_are_in_french_name_order_with_accents_ignored(
    language,
):
    language("fr")

    table = country_ranking(counts(CH=1, VA=1, SE=1, FI=1, EE=1), POPULATION, NO_DOMAIN)

    assert table["country"].head(5).tolist() == [
        "Estonie",
        "État de la Cité du Vatican",
        "Finlande",
        "Suède",
        "Suisse",
    ]
