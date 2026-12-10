"""Figure builders of the dashboard, on frames built by hand."""

import re

import pandas as pd
import pytest

from tracker.display.charts import (
    countries_bar,
    countries_map,
    country_only_chart,
    theme_of,
    timeline_chart,
)


def test_the_country_bars_keep_the_countries_tied_at_the_cut():
    # 14 countries with 2 events and 3 with 1: the 3 tie for place 15.
    events = [2] * 14 + [1] * 3
    counts = pd.DataFrame(
        {"country": [f"Country {n}" for n in range(17)], "events": events}
    )

    bars = countries_bar(counts).data[0]

    assert len(bars.y) == 17
    assert sorted(bars.x) == [1] * 3 + [2] * 14


def bars_counts(*lines):
    return pd.DataFrame(lines, columns=["code", "domain", "solid", "hatched"])


def test_the_solid_and_the_hatched_parts_of_each_country_add_up_to_its_total():
    counts = bars_counts(
        ("DE", "Air", 3, 1),
        ("DE", "Cyber", 2, 0),
        ("FR", "Air", 0, 2),
    )

    fig = country_only_chart(counts, theme_of(False))

    drawn = {}
    for trace in fig.data:
        if trace.type == "bar" and trace.x[0] is not None:
            for country, count in zip(trace.x, trace.y):
                drawn[country] = drawn.get(country, 0) + count
    assert drawn == {"Germany": 6, "France": 2}


def test_a_domain_of_the_counts_with_no_colour_stops_the_bars_with_a_key_error():
    counts = bars_counts(("DE", "Air", 1, 0), ("DE", "Unlisted", 1, 0))

    with pytest.raises(KeyError, match="Unlisted"):
        country_only_chart(counts, theme_of(False))


def test_the_bars_follow_the_order_of_the_domain_labels_not_the_counts():
    counts = bars_counts(("DE", "Cyber", 1, 0), ("DE", "Air", 1, 0))

    fig = country_only_chart(counts, theme_of(False))

    bars = [
        trace.name for trace in fig.data if trace.type == "bar" and trace.showlegend
    ]
    assert bars == ["Air", "Cyber"]


def timeline_frame():
    return pd.DataFrame({"line_date": pd.to_datetime(["2025-01-06"]), "value": ["Air"]})


def bars_frame():
    return bars_counts(("DE", "Air", 1, 0))


@pytest.mark.parametrize(
    "build, axes",
    [
        pytest.param(
            lambda: timeline_chart(timeline_frame(), theme_of(False), True, ()),
            2,
            id="timeline",
        ),
        pytest.param(
            lambda: country_only_chart(bars_frame(), theme_of(False)),
            4,
            id="bars",
        ),
        pytest.param(
            lambda: countries_bar(
                pd.DataFrame({"country": ["Germany"], "events": [1]})
            ),
            2,
            id="top15",
        ),
    ],
)
def test_bar_charts_do_not_take_drag_or_zoom(build, axes):
    fig = build()

    drawn = [fig.layout[key] for key in fig.layout if re.fullmatch(r"[xy]axis\d*", key)]
    assert len(drawn) == axes
    assert fig.layout.dragmode is False
    assert all(axis.fixedrange is True for axis in drawn)


def test_countries_map_does_not_take_drag():
    counts = pd.DataFrame({"country": ["Germany"], "iso3": ["DEU"], "events": [1]})

    fig = countries_map(counts, theme_of(False))

    assert fig.layout.dragmode is False
