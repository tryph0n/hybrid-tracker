import datetime
import logging
import re

import pandas as pd
import pytest

from tracker.display import charts, gnss_view

SHAPES = "gnss-cells-86035b69044a.geojson"


def layer_table(*periods):
    return pd.DataFrame(
        {
            "period": list(periods),
            "first_day": datetime.date(2026, 11, 1),
            "last_day": datetime.date(2026, 11, 30),
            "cell_id": 3,
            "low_quality_count": 1,
            "total_aircraft_count": 8,
            "days_with_data": 2,
        }
    )


@pytest.mark.parametrize(
    ("layer", "days"),
    [
        pytest.param(None, None, id="no-layer-file"),
        pytest.param(layer_table("30d"), None, id="no-row-for-the-period"),
    ],
)
def test_the_page_has_no_layer_without_data_for_the_period(layer, days):
    assert gnss_view.layer_period(layer, days) is None


def test_the_layer_of_a_period_keeps_its_rows_and_its_days():
    layer = layer_table("all", "30d")
    layer["last_day"] = [datetime.date(2026, 11, 30), datetime.date(2026, 11, 29)]

    found = gnss_view.layer_period(layer, 30)

    assert (found.period, found.shapes_name) == ("30d", SHAPES)
    assert found.rows["period"].tolist() == ["30d"]
    assert (found.first_day, found.last_day) == (
        datetime.date(2026, 11, 1),
        datetime.date(2026, 11, 29),
    )


def test_the_page_has_no_layer_when_the_shapes_file_is_missing_and_logs_it_once(
    monkeypatch, tmp_path, caplog
):
    monkeypatch.setattr(gnss_view, "STATIC_DIR", tmp_path)

    with caplog.at_level(logging.WARNING):
        first = gnss_view.layer_period(layer_table("all"), None)
        second = gnss_view.layer_period(layer_table("all"), None)

    assert first is None
    assert second is None
    assert caplog.text.count(f"The shapes file {SHAPES} is not in") == 1


def test_the_legend_gives_the_levels_with_their_bounds_the_mark_with_the_threshold_and_the_days():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    text = gnss_view.legend(found, dark=False)

    assert "Low: under 2%" in text
    assert "Medium: 2% to under 10%" in text
    assert "High: 10% or more" in text
    assert "Thick outline: 10 aircraft-hours or fewer in this period." in text
    assert "from 1 November 2026 to 30 November 2026" in text
    assert "Source: Stanford GPS Lab, rfi.stanford.edu." in text


def test_the_legend_says_low_navigation_quality_and_not_that_the_layer_shows_interference():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    text = gnss_view.legend(found, dark=False)

    assert (
        "The layer shows low navigation quality, not its cause: it may reflect "
        "interference or a fault in the equipment of an aircraft." in text
    )
    assert "shows interference" not in text


def test_the_legend_swatches_have_the_fill_of_each_level_in_the_theme():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    legends = {dark: gnss_view.legend(found, dark=dark) for dark in (False, True)}

    for dark, text in legends.items():
        swatches = re.findall(r'background="([^"]+)"', text)
        scale = charts.gnss_trace(
            charts.GnssLayer(found.rows, "/shapes.geojson"), dark
        ).colorscale
        assert swatches == [step[1] for step in scale]
    assert legends[False] != legends[True]


@pytest.mark.parametrize(
    ("days", "first"), [(7, "24 November"), (3, "28 November")], ids=["seven", "three"]
)
def test_the_warning_names_the_newest_days_that_it_is_given(days, first):
    found = gnss_view.layer_period(layer_table("30d"), 30)

    assert gnss_view.warning(found, days) == (
        f"The data of the last {days} days, from {first} 2026 to 30 November 2026, "
        "may be incomplete: the source can still change them."
    )


@pytest.mark.parametrize(
    ("lang", "value", "digits"),
    [("en", 2.5, "2.5"), ("fr", 2.5, "2,5"), ("fr", 10, "10")],
    ids=["english-point", "french-comma", "whole-number"],
)
def test_a_bound_is_written_with_the_decimal_mark_of_the_page_language(
    language, lang, value, digits
):
    language(lang)

    assert digits in gnss_view.percent(value)
    assert gnss_view.percent(value).count(".") == digits.count(".")
