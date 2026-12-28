import datetime
import logging

import pandas as pd
import pytest

from tracker.display import gnss_look, gnss_view
from tracker.gnss_cells import read_table

SHAPES = gnss_view.ShapesNames(
    small="gnss-cells-86035b69044a.geojson", larger=read_table()["coarse_file"]
)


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

    assert (found.period, found.shapes) == ("30d", SHAPES)
    assert found.rows["period"].tolist() == ["30d"]
    assert (found.first_day, found.last_day) == (
        datetime.date(2026, 11, 1),
        datetime.date(2026, 11, 29),
    )


@pytest.mark.parametrize(
    ("present", "missing"), [SHAPES, SHAPES[::-1]], ids=["no-larger", "no-small"]
)
def test_the_page_has_no_layer_when_a_shapes_file_is_missing_and_logs_it_once(
    monkeypatch, tmp_path, caplog, present, missing
):
    (tmp_path / present).touch()
    monkeypatch.setattr(gnss_view, "STATIC_DIR", tmp_path)

    with caplog.at_level(logging.WARNING):
        first = gnss_view.layer_period(layer_table("all"), None)
        second = gnss_view.layer_period(layer_table("all"), None)

    assert first is None
    assert second is None
    assert [r.getMessage().split(" is not in")[0] for r in caplog.records] == [
        f"The shapes file {missing}"
    ]


def test_the_legend_keeps_the_signal_with_its_dates_the_outline_sentence_and_the_source():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    text = gnss_view.legend(found)

    assert "from 1 November 2026 to 30 November 2026" in text
    assert (
        "In a cell with a strong outline, one aircraft-hour with low navigation "
        "quality is enough to make the cell high." in text
    )
    assert "Source: Stanford GPS Lab, rfi.stanford.edu." in text


def test_the_legend_no_longer_holds_the_levels_or_the_definition_of_the_outline_of_the_key():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    text = gnss_view.legend(found)

    for entry in gnss_view.key_entries(dark=False):
        assert entry.text not in text
    assert "Low: under" not in text


def test_the_legend_says_low_navigation_quality_and_not_that_the_layer_shows_interference():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    text = gnss_view.legend(found)

    assert (
        "The layer shows low navigation quality, not its cause: it may reflect "
        "interference or a fault in the equipment of an aircraft." in text
    )
    assert "shows interference" not in text


def test_the_legend_says_what_the_larger_cells_do_right_after_the_first_paragraph():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    legend = gnss_view.legend(found)
    first, second, *_ = legend.split("\n\n")

    assert "in each cell, from 1 November 2026 to 30 November 2026." in first
    assert "H3" not in legend
    assert "45 km" in second
    assert "120 km" in second


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_key_gives_the_levels_with_the_fill_of_the_theme_then_the_outline(dark):
    entries = gnss_view.key_entries(dark)

    assert [e.text for e in entries] == [
        "Low: under 2%",
        "Medium: 2% to under 10%",
        "High: 10% or more",
        "Strong outline: 10 aircraft-hours or fewer",
    ]
    assert [e.fill for e in entries[:3]] == [
        gnss_look.fill_rgba(level, dark) for level in gnss_look.LEVELS
    ]
    assert entries[3].fill is None
    assert entries[3].outline == gnss_look.look(dark).mark.color
    assert all(e.outline is None for e in entries[:3])


def test_the_fills_of_the_key_differ_between_the_themes():
    light, dark = (gnss_view.key_entries(d) for d in (False, True))

    assert [e.fill for e in light[:3]] != [e.fill for e in dark[:3]]


def test_the_warning_names_the_newest_days_that_it_is_given():
    found = gnss_view.layer_period(layer_table("30d"), 30)

    assert gnss_view.warning(found, 3) == (
        "The data of the last 3 days, from 28 November 2026 to 30 November 2026, "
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
