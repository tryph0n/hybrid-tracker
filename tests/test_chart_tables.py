"""The tables behind the charts: the same counts as the bars, from frames built by hand."""

import pandas as pd
import pytest
from colour_helpers import config_theme

from tracker.display import charts
from tracker.display.chart_tables import country_table, domain_table, timeline_table

DOMAINS = ["Air", "Sabotage", "Cyber"]


def memberships(rows: list[tuple[str, str, int]]) -> pd.DataFrame:
    """One line for each (date, domain, incident number), as `memberships` gives them."""
    return pd.DataFrame(
        {
            "line_date": pd.to_datetime([r[0] for r in rows]),
            "value": [r[1] for r in rows],
            "cluster_id": [r[2] for r in rows],
        }
    )


IN_DOMAIN = memberships(
    [
        ("2026-03-02", "Cyber", 1),
        ("2026-03-04", "Cyber", 2),
        ("2026-03-04", "Air", 2),
        ("2026-03-20", "Sabotage", 3),
        ("2026-04-01", "Cyber", 4),
    ]
)


@pytest.mark.parametrize(
    ("weekly", "expected"),
    [
        pytest.param(
            True,
            [
                ["2026-03-02", 1, None, 2],
                ["2026-03-16", None, 1, None],
                ["2026-03-30", None, None, 1],
            ],
            id="weeks-start-on-monday-and-skip-empty-weeks",
        ),
        pytest.param(
            False,
            [["2026-03", 1, 1, 2], ["2026-04", None, None, 1]],
            id="months",
        ),
    ],
)
def test_the_timeline_table_gives_the_counts_of_each_bin_and_domain(weekly, expected):
    table = timeline_table(IN_DOMAIN, weekly, DOMAINS)

    assert list(table.columns)[1:] == DOMAINS
    assert table.columns[0] == ("Week starting" if weekly else "Month")
    cells = table.astype(object).where(table.notna(), None).values.tolist()
    assert cells == expected


def test_the_timeline_table_has_the_counts_of_the_bars_of_the_chart():
    table = timeline_table(IN_DOMAIN, False, DOMAINS)
    figure = charts.timeline_chart(IN_DOMAIN, config_theme(False), False, ())

    bars = {
        (str(x)[:7], trace.name): int(y)
        for trace in figure.data
        for x, y in zip(trace.x, trace.y, strict=True)
    }
    cells = {
        (row[table.columns[0]], domain): int(row[domain])
        for _, row in table.iterrows()
        for domain in DOMAINS
        if pd.notna(row[domain])
    }
    assert cells == bars


def test_a_timeline_with_no_incident_gives_a_table_with_no_row():
    table = timeline_table(memberships([]), True, DOMAINS)

    assert list(table.columns) == ["Week starting"]
    assert table.empty


def test_a_timeline_of_one_domain_has_one_domain_column():
    one = memberships([("2026-03-02", "Cyber", 1)])

    table = timeline_table(one, False, DOMAINS)

    assert list(table.columns) == ["Month", "Cyber"]
    assert table.values.tolist() == [["2026-03", 1]]


def test_the_domain_table_counts_each_incident_once_in_each_of_its_domains():
    table = domain_table(IN_DOMAIN, DOMAINS)

    assert table.values.tolist() == [["Air", 1], ["Sabotage", 1], ["Cyber", 3]]
    assert list(table.columns) == ["Domain", "Incidents"]


def test_the_domain_table_has_the_values_of_the_bars_of_the_chart():
    table = domain_table(IN_DOMAIN, DOMAINS)
    theme = config_theme(False)

    figure = charts.domain_mix_chart(IN_DOMAIN, theme)

    assert list(figure.data[0].y) == list(table["Domain"])
    assert list(figure.data[0].x) == list(table["Incidents"])


def test_a_domain_table_with_no_incident_has_no_row():
    assert domain_table(memberships([]), DOMAINS).empty


BY_COUNTRY = pd.DataFrame({"code": ["FR", "DE", "PL"], "events": [3, 3, 1]})
BY_COUNTRY_DOMAIN = pd.DataFrame(
    {
        "code": ["FR", "FR", "DE", "PL"],
        "domain": ["Cyber", "Air", "Cyber", "Sabotage"],
        "events": [2, 2, 3, 1],
    }
)


def test_the_country_table_lists_the_top_countries_in_the_order_of_the_bars():
    table = country_table(BY_COUNTRY_DOMAIN, BY_COUNTRY, DOMAINS, 2)

    assert list(table.columns) == ["Country", "Incidents", "Air", "Cyber"]
    cells = table.astype(object).where(table.notna(), None).values.tolist()
    assert cells == [["France", 3, 2, 2], ["Germany", 3, None, 3]]


def test_the_country_table_has_the_counts_of_the_bars_of_the_chart():
    table = country_table(BY_COUNTRY_DOMAIN, BY_COUNTRY, DOMAINS, 10)
    figure = charts.country_domain_chart(
        BY_COUNTRY_DOMAIN, BY_COUNTRY, config_theme(False), 10
    )

    bars = {
        (country, trace.name): int(x)
        for trace in figure.data
        for country, x in zip(trace.y, trace.x, strict=True)
        if x
    }
    cells = {
        (row["Country"], domain): int(row[domain])
        for _, row in table.iterrows()
        for domain in DOMAINS
        if domain in table and pd.notna(row[domain])
    }
    assert cells == bars


def test_the_country_table_with_no_country_has_no_row():
    none = pd.DataFrame({"code": [], "domain": [], "events": []})

    table = country_table(none, pd.DataFrame({"code": [], "events": []}), DOMAINS, 10)

    assert table.empty
