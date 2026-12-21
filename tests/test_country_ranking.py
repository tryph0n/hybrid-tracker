"""The ranking of the European states by incidents."""

import pandas as pd
import pytest

from tracker.display.countries import country_ranking, rank_by_rate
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


def ranking(**by_code: int) -> pd.DataFrame:
    return country_ranking(counts(**by_code), POPULATION).set_index("code")


def test_every_state_of_the_list_has_a_row_with_no_incident_and_no_other_code():
    table = ranking(FR=3, RU=7, EU=9)

    assert set(table.index) == EUROPEAN_STATES
    assert len(table) == 43
    assert table.loc["DE", "events"] == 0
    assert table.loc["FR", "events"] == 3


def test_the_ranking_of_no_count_lists_the_43_states_at_rank_one_in_name_order():
    table = country_ranking(counts(), POPULATION)

    assert len(table) == 43
    assert set(table["rank"]) == {1}
    assert table["country"].tolist() == sorted(table["country"])


def test_equal_counts_share_one_rank_and_sit_in_country_name_order():
    table = country_ranking(counts(FR=5, DE=2, PL=2, EE=2, AD=1), POPULATION)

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


def test_the_rate_order_ranks_by_the_rate_as_the_table_shows_it_and_puts_states_with_no_rate_last():
    table = rank_by_rate(
        country_ranking(counts(MC=1, EE=3, FR=17, DE=21, BE=1, AD=2, VA=5), POPULATION)
    )

    assert table["code"].head(5).tolist() == ["MC", "EE", "FR", "DE", "BE"]
    assert table["rank"].head(5).tolist() == [1, 2, 3, 3, 5]
    assert set(table["rank"][5:41]) == {6}
    assert table["code"].tail(2).tolist() == ["AD", "VA"]
    assert table["rank"].tail(2).isna().all()
    assert table["rank"][5:41].notna().all()
    assert len(table) == 43
