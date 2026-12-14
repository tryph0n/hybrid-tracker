"""The ranking of the European states by incidents, and the domain mix chart."""

import pandas as pd
import pytest

from tracker.display.charts import domain_mix_chart, theme_of
from tracker.display.countries import country_ranking
from tracker.display.views import count_by_country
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
        pytest.param("EE", 3, 3.0, id="whole-rate"),
        pytest.param("MC", 1, 10.0, id="at-the-threshold"),
        pytest.param("AD", 4, None, id="one-person-under-the-threshold"),
        pytest.param("VA", 2, None, id="no-population-figure"),
    ],
)
def test_the_rate_is_the_count_per_million_for_a_state_of_100000_people_or_more(
    code, events, rate
):
    table = ranking(**{code: events})

    if rate is None:
        assert pd.isna(table.loc[code, "rate"])
    else:
        assert table.loc[code, "rate"] == pytest.approx(rate)
    assert table.loc[code, "events"] == events


def test_the_population_column_holds_the_figure_and_nothing_for_the_holy_see():
    table = ranking()

    assert table.loc["AD", "population"] == 99_999
    assert pd.isna(table.loc["VA", "population"])


def test_the_ranking_reads_the_counts_of_count_by_country():
    in_country = pd.DataFrame({"value": ["FR", "FR", "DE", "XX"]})

    table = country_ranking(count_by_country(in_country), POPULATION)

    assert table["code"].head(2).tolist() == ["FR", "DE"]
    assert table["events"].head(3).tolist() == [2, 1, 0]


def test_the_domain_mix_counts_each_incident_once_in_each_domain_in_the_domain_colours():
    theme = theme_of(False)
    air, sabotage = list(theme.colors)[:2]
    in_domain = pd.DataFrame(
        {
            "cluster_id": ["a", "b", "b", "c"],
            "value": [sabotage, sabotage, air, sabotage],
        }
    )

    fig = domain_mix_chart(in_domain, theme)

    bar = fig.data[0]
    assert list(bar.y) == [air, sabotage]
    assert list(bar.x) == [1, 3]
    assert list(bar.marker.color) == [theme.colors[air], theme.colors[sabotage]]
