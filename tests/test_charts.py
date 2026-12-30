"""Figure builders of the dashboard, on frames built by hand."""

import re
from datetime import date

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest
from colour_helpers import config_colours, config_theme, contrast, land_colour
from conftest import ROOT

from tracker.display import charts, gnss_coarse, gnss_look
from tracker.display.basemap import NUMBER_FONT, basemap, read_style
from tracker.display.charts import (
    COUNTRY_BOXES,
    countries_box,
    countries_map,
    country_only_chart,
    coverage_chart,
    map_view,
    points_map,
    static_url,
    timeline_chart,
)
from tracker.display.colours import blend
from tracker.display.country_map import outline_name
from tracker.display.labels import FIELD_LABELS
from tracker.display.views import Place, stop_mark
from tracker.paths import STATIC_DIR
from tracker.schema import EUROPEAN_STATES

STYLE_URL = "/app/static/style.json"


def test_a_figure_text_and_the_domain_legend_follow_the_language_of_the_session(
    labels_catalogue, language
):
    counts = counts_of(["BE"])
    url = "/app/static/f.geojson"
    language("fr")
    assert (
        countries_map(counts, config_theme(False), url).data[1].colorbar.title.text
        == "Signalements"
    )
    assert list(config_theme(False).colors)[:2] == ["Aerien", "Sabotage"]
    language("en")
    assert (
        countries_map(counts, config_theme(False), url).data[1].colorbar.title.text
        == "Incidents"
    )
    assert list(config_theme(False).colors)[:2] == ["Air", "Sabotage"]


@pytest.mark.parametrize(
    ("code", "word"), [("fr", "Signalements"), ("en", "Incidents")]
)
def test_the_scale_of_each_incident_chart_is_titled_incidents_in_the_session_language(
    labels_catalogue, language, code, word
):
    language(code)
    theme = config_theme(False)
    air = next(iter(theme.colors))
    in_domain = pd.DataFrame({"cluster_id": ["a"], "value": [air]})

    mix = charts.domain_mix_chart(in_domain, theme)
    stacked = charts.country_domain_chart(*country_counts(("DE", air, 1)), theme, top=1)
    shape = countries_map(counts_of(["BE"]), theme, "/app/static/f.geojson").data[1]

    assert mix.layout.xaxis.title.text == word
    assert stacked.layout.xaxis.title.text == word
    assert shape.colorbar.title.text == word


@pytest.mark.parametrize(
    ("code", "colon"), [("fr", "\u00a0:"), ("en", ":")], ids=["fr", "en"]
)
def test_the_hover_template_of_each_incident_chart_joins_label_and_count_in_the_page_language(
    language, code, colon
):
    language(code)
    theme = config_theme(False)
    air = next(iter(theme.colors))
    in_domain = pd.DataFrame({"cluster_id": ["a"], "value": [air]})
    timeline = in_domain.assign(line_date=pd.Timestamp("2026-12-02"))

    mix = charts.domain_mix_chart(in_domain, theme)
    stacked = charts.country_domain_chart(*country_counts(("DE", air, 1)), theme, top=1)
    bins = timeline_chart(timeline, theme, True, ())

    assert mix.data[0].hovertemplate == f"%{{y}}{colon} %{{x}}<extra></extra>"
    assert stacked.data[0].hovertemplate == (
        f"%{{y}}, %{{fullData.name}}{colon} %{{x}}<extra></extra>"
    )
    assert bins.data[0].hovertemplate == (
        f"%{{x}}, %{{fullData.name}}{colon} %{{y}}<extra></extra>"
    )


def country_counts(*lines):
    """The two frames of `country_domain_chart` from (code, domain, events) lines.

    The total of a country is the sum of its lines: one domain for each incident.
    """
    by_domain = pd.DataFrame(lines, columns=["code", "domain", "events"])
    by_country = by_domain.groupby("code", as_index=False)["events"].sum()
    return by_domain, by_country


def bars_counts(*lines):
    return pd.DataFrame(lines, columns=["code", "domain", "solid", "hatched"])


def test_the_solid_and_the_hatched_parts_of_each_country_add_up_to_its_total():
    counts = bars_counts(
        ("DE", "Air", 3, 1),
        ("DE", "Cyber", 2, 0),
        ("FR", "Air", 0, 2),
    )

    fig = country_only_chart(counts, config_theme(False), 15)

    drawn = {}
    for trace in fig.data:
        if trace.type == "bar" and trace.x != (None,):
            for count, country in zip(trace.x, trace.y):
                drawn[country] = drawn.get(country, 0) + count
    assert drawn == {"Germany": 6, "France": 2}


def test_a_domain_of_the_counts_with_no_colour_stops_the_bars_with_a_key_error():
    counts = bars_counts(("DE", "Air", 1, 0), ("DE", "Unlisted", 1, 0))

    with pytest.raises(KeyError, match="Unlisted"):
        country_only_chart(counts, config_theme(False), 15)


def test_the_bars_run_across_with_the_largest_total_at_the_top_and_its_total_at_the_end():
    counts = bars_counts(
        ("FR", "Air", 1, 0),
        ("DE", "Air", 1000, 234),
        ("DE", "Cyber", 2, 0),
        ("AT", "Air", 1, 0),
    )

    fig = country_only_chart(counts, config_theme(False), 15)

    assert fig.layout.yaxis.autorange == "reversed"
    assert list(fig.layout.yaxis.categoryarray) == ["Germany", "Austria", "France"]
    (totals,) = [trace for trace in fig.data if trace.text is not None]
    assert (list(totals.y), list(totals.x), list(totals.text)) == (
        ["Germany", "Austria", "France"],
        [0, 0, 0],
        ["1,236", "1", "1"],
    )
    assert totals.textposition == "outside"
    assert totals.showlegend is False
    assert totals.legendgroup is None
    assert totals.cliponaxis is False
    assert totals.hoverinfo == "skip"
    assert fig.layout.barmode == "stack"
    assert fig.data[-1] is totals


def test_the_chart_draws_only_the_countries_up_to_the_limit_and_grows_with_them():
    counts = bars_counts(("DE", "Air", 3, 0), ("FR", "Air", 2, 0), ("AT", "Air", 1, 0))

    some = country_only_chart(counts, config_theme(False), 2)
    every = country_only_chart(counts, config_theme(False), 3)
    one = country_only_chart(counts, config_theme(False), 1)

    assert list(some.layout.yaxis.categoryarray) == ["Germany", "France"]
    assert list(every.layout.yaxis.categoryarray) == ["Germany", "France", "Austria"]
    assert (
        every.layout.height - some.layout.height
        == some.layout.height - one.layout.height
        > 0
    )


def test_the_bars_follow_the_order_of_the_domain_labels_not_the_counts():
    counts = bars_counts(("DE", "Cyber", 1, 0), ("DE", "Air", 1, 0))

    fig = country_only_chart(counts, config_theme(False), 15)

    bars = [
        trace.name for trace in fig.data if trace.type == "bar" and trace.showlegend
    ]
    assert bars == ["Air", "Cyber"]


def test_a_part_with_no_incident_has_no_hover_in_the_bars():
    counts = bars_counts(
        ("DE", "Air", 3, 1),
        ("DE", "Cyber", 2, 0),
        ("FR", "Air", 0, 2),
    )

    fig = country_only_chart(counts, config_theme(False), 15)

    bars = {
        (trace.name, bool(trace.marker.pattern.shape)): dict(
            zip(trace.y, trace.customdata)
        )
        for trace in fig.data
        if trace.type == "bar" and trace.x != (None,) and trace.legendgroup
    }
    assert bars == {
        ("Air", False): {
            "Germany": "Air<br>4 incidents: 3 name only Germany, 1 also name other countries"
        },
        ("Air", True): {
            "Germany": "Air<br>4 incidents: 3 name only Germany, 1 also name other countries",
            "France": "Air<br>2 incidents: 0 name only France, 2 also name other countries",
        },
        ("Cyber", True): {},
        ("Cyber", False): {
            "Germany": "Cyber<br>2 incidents: 2 name only Germany, 0 also name other countries"
        },
    }


def timeline_frame():
    return pd.DataFrame({"line_date": pd.to_datetime(["2025-01-06"]), "value": ["Air"]})


def bars_frame():
    return bars_counts(("DE", "Air", 1, 0))


@pytest.mark.parametrize(
    "build, axes",
    [
        pytest.param(
            lambda: timeline_chart(timeline_frame(), config_theme(False), True, ()),
            2,
            id="timeline",
        ),
        pytest.param(
            lambda: country_only_chart(bars_frame(), config_theme(False), 15),
            2,
            id="bars",
        ),
    ],
)
def test_bar_charts_do_not_take_drag_or_zoom(build, axes):
    fig = build()

    drawn = [fig.layout[key] for key in fig.layout if re.fullmatch(r"[xy]axis\d*", key)]
    assert len(drawn) == axes
    assert fig.layout.dragmode is False
    assert all(axis.fixedrange is True for axis in drawn)


def counts_of(codes):
    return pd.DataFrame(
        {
            "code": codes,
            "country": [f"name {code}" for code in codes],
            "events": 3,
            "no_point": 1,
        }
    )


@pytest.mark.parametrize(
    ("base_path", "url"),
    [
        pytest.param("", "/app/static/f.geojson", id="no-base-path"),
        pytest.param("x", "/x/app/static/f.geojson", id="bare-base-path"),
        pytest.param("/x/", "/x/app/static/f.geojson", id="slashed-base-path"),
    ],
)
def test_static_url_puts_the_base_path_before_the_static_route(base_path, url):
    assert static_url("f.geojson", base_path) == url


FRAME = {"lon": 10.0, "lat": 53.0, "scale": 1.0}
LUXEMBOURG = {"LU": (5.72, 49.45, 6.49, 50.17)}
ICELAND_CYPRUS = {
    "IS": (-24.48, 63.39, -13.5, 71.14),
    "CY": (32.3, 34.57, 34.05, 35.18),
}


@pytest.mark.parametrize(
    ("codes", "box"),
    [
        pytest.param([], None, id="no-country"),
        pytest.param(["UA"], None, id="no-box"),
        pytest.param(["UA", "MT"], (14.18, 35.82, 14.57, 36.08), id="one-has-a-box"),
        pytest.param(["MT", "CY"], (14.18, 34.57, 34.05, 36.08), id="around-both"),
        pytest.param(["ES"], (-18.2, 27.6, 4.32, 43.76), id="with-the-canary-islands"),
    ],
)
def test_the_box_of_the_picked_countries_holds_each_one_that_has_a_box(codes, box):
    assert countries_box(codes) == box


@pytest.mark.parametrize(
    ("boxes", "counted"),
    [
        pytest.param(LUXEMBOURG, set(), id="no-counted-state"),
        pytest.param(LUXEMBOURG, {"VA"}, id="counted-code-with-no-shape"),
    ],
)
def test_map_view_is_the_frame_of_the_ranges_when_no_counted_state_has_a_shape(
    boxes, counted
):
    assert map_view(boxes, counted) == FRAME


@pytest.mark.parametrize(
    ("boxes", "counted", "lon", "lat", "scale"),
    [
        pytest.param(LUXEMBOURG, {"LU"}, 6.105, 49.81, 51.42, id="one-small-state"),
        pytest.param(
            ICELAND_CYPRUS, {"IS", "CY"}, 4.785, 52.855, 0.930, id="states-far-apart"
        ),
        pytest.param(
            {**LUXEMBOURG, **ICELAND_CYPRUS},
            {"IS", "CY"},
            4.785,
            52.855,
            0.930,
            id="uncounted-state-is-ignored",
        ),
    ],
)
def test_map_view_fits_the_box_of_the_counted_states(boxes, counted, lon, lat, scale):
    view = map_view(boxes, counted)

    assert view["lon"] == pytest.approx(lon)
    assert view["lat"] == pytest.approx(lat)
    assert view["scale"] == pytest.approx(scale, rel=0.002)


@pytest.mark.parametrize("dark", [False, True])
def test_countries_map_traces_hold_the_url_and_split_counted_from_other_shapes(dark):
    theme = config_theme(dark)

    fig = countries_map(counts_of(["LU", "XK"]), theme, "/app/static/f.geojson")

    base, counted = fig.data
    assert [base.geojson, counted.geojson] == ["/app/static/f.geojson"] * 2
    assert base.featureidkey == counted.featureidkey == "properties.ISO_A2_EH"
    assert sorted(counted.locations) == ["LU", "XK"]
    assert set(base.locations) == EUROPEAN_STATES - {"LU", "XK"}
    assert base.marker.line.color == counted.marker.line.color == theme.border
    assert base.colorscale[0][1] == base.colorscale[-1][1] == "rgba(0,0,0,0)"
    assert fig.layout.geo.fitbounds is False
    assert fig.layout.geo.visible is False
    assert fig.layout.dragmode is False


@pytest.mark.parametrize(
    ("dark", "colours"),
    [
        pytest.param(
            False,
            [
                "rgb(152, 184, 204)",
                "rgb(104, 146, 175)",
                "rgb(64, 109, 143)",
                "rgb(40, 74, 102)",
                "rgb(25, 40, 55)",
            ],
            id="light",
        ),
        pytest.param(
            True,
            [
                "rgb(13, 54, 107)",
                "rgb(31, 93, 170)",
                "rgb(57, 135, 229)",
                "rgb(134, 182, 240)",
                "rgb(205, 226, 251)",
            ],
            id="dark",
        ),
    ],
)
def test_countries_map_colours_five_flat_classes_with_fixed_ends(dark, colours):
    counts = counts_of(["LU", "BE", "FR"]).assign(events=[1, 49, 1500])

    counted = countries_map(counts, config_theme(dark), "/app/static/f.geojson").data[1]

    stops = [(position, colour) for position, colour in counted.colorscale]
    assert stops == [
        (position, colour)
        for index, colour in enumerate(colours)
        for position in (index / 5, (index + 1) / 5)
    ]
    assert (counted.zmin, counted.zmax) == (-0.5, 4.5)
    assert list(counted.z) == [0, 2, 4]


def test_countries_map_hover_reads_the_count_and_the_key_lies_under_the_map():
    counts = counts_of(["LU", "FR"]).assign(events=[7, 12345], no_point=[0, 1])

    counted = countries_map(counts, config_theme(False), "/app/static/f.geojson").data[
        1
    ]

    assert list(counted.hovertext) == [
        "name LU<br>7 incidents, 0 with no point on the map",
        "name FR<br>12,345 incidents, 1 with no point on the map",
    ]
    assert counted.colorbar.orientation == "h"
    assert counted.colorbar.y == 0
    assert counted.colorbar.yanchor == "top"
    assert counted.colorbar.title.text == "Incidents"
    assert list(counted.colorbar.ticktext) == ["1-9", "10-24", "25-49", "50-99", "100+"]
    assert list(counted.colorbar.tickvals) == [0, 1, 2, 3, 4]


@pytest.mark.parametrize(
    ("count", "expected"),
    [(1, 0), (9, 0), (10, 1), (24, 1), (25, 2), (49, 2), (50, 3), (99, 3), (100, 4)],
)
def test_count_class_changes_at_each_limit(count, expected):
    assert charts.count_class(count) == expected


def test_countries_map_with_the_43_states_counted_holds_no_shape():
    codes = sorted(EUROPEAN_STATES)

    fig = countries_map(counts_of(codes), config_theme(False), "/app/static/f.geojson")

    assert set(fig.data[1].locations) == EUROPEAN_STATES <= set(COUNTRY_BOXES)
    assert len(fig.to_json()) < 20_000


LONG_TITLE = "A very long title that has to wrap at about forty characters"


def map_frames(extra_titles=(), single_title="c"):
    """Located incidents: two at one place (one in two domains), one alone."""
    titles = ["a", "b", "c", *extra_titles]
    located = pd.DataFrame(
        {
            "cluster_id": titles,
            "lat": [50.0, 50.0, 51.0] + [52.0] * len(extra_titles),
            "lon": [8.0, 8.0, 9.0] + [10.0] * len(extra_titles),
            "date": pd.date_range("2025-01-01", periods=len(titles)),
            "title": [*titles[:2], single_title, *titles[3:]],
            "place": "Somewhere",
            "date_precision": "day",
            "geo_precision": "exact",
            "category_label": "Cat",
            "drone_presence_label": "",
            "attribution_label": "",
            "attributed_by_label": "",
            "actor_names": "",
        }
    )
    in_domain = pd.DataFrame(
        {
            "cluster_id": ["a", "b", "b", "c", *extra_titles],
            "value": [
                "Air",
                "Air",
                "Sabotage",
                "Air",
                *["Violence"] * len(extra_titles),
            ],
        }
    )
    return located, in_domain


def with_points(fig):
    """The traces of a points map that hold an incident: it has one for each colour."""
    return [trace for trace in fig.data if trace.lat != (None,)]


def test_the_markers_take_the_domain_colour_or_the_ink():
    theme = config_theme(False)

    fig = points_map(*map_frames(), theme, STYLE_URL, NUMBER_FONT)

    traces = {trace.name: trace for trace in fig.data if trace.showlegend}
    assert list(traces) == ["Air", "Several domains"]
    assert traces["Air"].marker.color == theme.colors["Air"]
    assert traces["Several domains"].marker.color == theme.ink


def test_a_place_of_three_incidents_draws_three_points_and_a_place_of_one_draws_one():
    located, _ = map_frames(["d"])
    located["lat"] = [50.0, 50.0, 50.0, 50.0045]
    located["lon"] = 8.0
    in_domain = pd.DataFrame({"cluster_id": ["a", "b", "c", "d"], "value": ["Air"] * 4})

    (trace,) = with_points(
        points_map(located, in_domain, config_theme(False), STYLE_URL, NUMBER_FONT)
    )

    assert list(trace.lat) == [50.0, 50.0, 50.0, 50.0045]
    assert list(trace.marker.size) == [20, 20, 20, 9]
    assert trace.hovertext[0] == trace.hovertext[1] == trace.hovertext[2]
    assert trace.hovertext[0].startswith("<b>3 incidents here</b>")
    assert trace.hovertext[3] != trace.hovertext[0]
    assert trace.cluster.enabled is True
    assert trace.cluster.maxzoom == 5


@pytest.mark.parametrize("dark", [False, True])
def test_the_group_discs_have_the_colour_of_their_trace_and_a_radius_of_half_the_marker_size(
    dark,
):
    theme = config_theme(dark)

    fig = points_map(*every_colour_frames(theme), theme, STYLE_URL, NUMBER_FONT)

    for trace in fig.data:
        assert trace.cluster.color == trace.marker.color
        size, step = trace.cluster.size, trace.cluster.step
        radius = {
            count: size[sum(count >= bound for bound in step)]
            for count in (2, 9, 10, 99, 100)
        }
        assert radius == {2: 10, 9: 10, 10: 13, 99: 13, 100: 16}
        assert len(step) == len(size) - 1


@pytest.mark.parametrize("dark", [False, True])
def test_the_black_number_of_a_group_keeps_4_5_to_1_on_the_land_of_each_style(dark):
    theme = config_theme(dark)
    land = land_colour(basemap(dark, "en").style_file)

    fig = points_map(*every_colour_frames(theme), theme, STYLE_URL, NUMBER_FONT)

    assert len(fig.data) == 9
    for trace in fig.data:
        disc = blend(trace.cluster.color, land, trace.cluster.opacity)
        assert contrast("#000000", disc) >= 4.5, trace.name


def every_colour_frames(theme):
    """One place for each domain colour, and one place with two domains."""
    labels = list(theme.colors)
    count = len(labels) + 1
    located = pd.DataFrame(
        {
            "cluster_id": [str(n) for n in range(count)],
            "lat": [40.0 + n for n in range(count)],
            "lon": [8.0] * count,
            "date": pd.date_range("2025-01-01", periods=count),
            "title": "t",
            "place": "Somewhere",
            "date_precision": "day",
            "geo_precision": "exact",
            "category_label": "Cat",
            "drone_presence_label": "",
            "attribution_label": "",
            "attributed_by_label": "",
            "actor_names": "",
        }
    )
    in_domain = pd.DataFrame(
        {
            "cluster_id": [str(n) for n in range(len(labels))] + [str(count - 1)] * 2,
            "value": [*labels, labels[0], labels[1]],
        }
    )
    return located, in_domain


def test_a_map_of_one_colour_still_has_its_legend_entry():
    located, in_domain = map_frames()
    in_domain = in_domain[in_domain["value"] == "Air"]

    fig = points_map(located, in_domain, config_theme(False), STYLE_URL, NUMBER_FONT)

    assert [t.name for t in fig.data if t.showlegend] == ["Air"]


def test_the_title_of_a_place_with_one_incident_wraps_at_forty_characters():
    fig = points_map(
        *map_frames(single_title=LONG_TITLE),
        config_theme(False),
        STYLE_URL,
        NUMBER_FONT,
    )

    (air,) = [trace for trace in fig.data if trace.name == "Air"]
    lines = air.hovertext[0].split("<br>")
    assert lines[:2] == [
        "<b>A very long title that has to wrap at",
        "about forty characters</b>",
    ]
    assert all(len(line) <= 40 or " " not in line for line in lines)


def test_the_hover_of_a_place_with_one_incident_marks_an_approximate_date():
    located, _ = map_frames()
    row = located.iloc[2].copy()
    row["date_precision"] = "approximate"

    lines = charts.incident_hover(row, ["Air"]).split("<br>")

    assert "Date: 2025-01-03~" in lines


def test_the_hover_of_a_place_with_one_incident_keeps_each_french_colon_with_its_label(
    marked_french_catalogue, language
):
    language("fr")
    located, _ = map_frames()
    row = located.iloc[2].copy()
    row["actor_names"] = "A very long list of actor names that has to wrap, " * 2

    text = charts.incident_hover(row, ["Air", "Cyber"])

    lines = text.split("<br>")
    assert "[fr] Date\u00a0: 2025-01-03" in lines
    assert "[fr] Domain\u00a0: Air, Cyber" in lines
    assert not any(line.startswith(":") for line in lines)
    assert text.count("\u00a0:") == 9


@pytest.mark.parametrize("french", [False, True], ids=["english", "french"])
def test_the_hover_of_a_place_names_each_field_with_the_word_of_the_field_labels(
    marked_french_catalogue, language, french
):
    language("fr" if french else "en")
    located, _ = map_frames()
    colon = "\u00a0:" if french else ":"

    text = charts.incident_hover(located.iloc[2], ["Air", "Cyber"])

    lines = text.split("<br>")
    for field in (
        "date",
        "place",
        "domain",
        "category",
        "drone_presence",
        "attribution",
        "attributed_by",
        "actors",
    ):
        assert any(
            line.startswith(f"{FIELD_LABELS[field]}{colon}") for line in lines
        ), field


def test_the_hover_of_a_place_with_several_incidents_keeps_each_french_colon_with_its_label(
    marked_french_catalogue, language
):
    language("fr")
    located, _ = map_frames(["x", "y"])
    place = Place(52.0, 10.0, located.iloc[3:], {"Violence": 2})

    lines = charts.place_hover(place).split("<br>")

    assert "Violence\u00a0: 2" in lines
    assert any(line.startswith("[fr] Point\u00a0: ") for line in lines)
    assert not any(line.startswith(":") for line in lines)


@pytest.mark.parametrize("dark", [False, True])
def test_the_points_map_holds_the_style_url_and_the_number_font_that_it_gets(dark):
    fig = points_map(
        *map_frames(), config_theme(dark), "/b/app/static/s.json", "Some Font"
    )

    assert fig.layout.map.style == "/b/app/static/s.json"
    assert [trace.textfont.family for trace in fig.data] == ["Some Font"] * len(
        fig.data
    )


@pytest.mark.parametrize(
    ("lang", "line"), [("en", "+1,001 more"), ("fr", "[fr] +1\u202f001 more")]
)
def test_the_more_line_of_a_place_hover_writes_its_count_with_the_mark_of_the_page(
    marked_french_catalogue, language, lang, line
):
    language(lang)
    located, _ = map_frames([f"t{n}" for n in range(1006)])
    place = Place(52.0, 10.0, located.iloc[3:], {"Violence": 1006})

    assert charts.place_hover(place).endswith(f"<br>{line}")


def test_the_hover_of_a_place_gives_the_count_of_each_domain_five_incidents_and_the_rest():
    located, in_domain = map_frames([f"{LONG_TITLE} {n}" for n in range(7)])

    fig = points_map(located, in_domain, config_theme(False), STYLE_URL, NUMBER_FONT)

    (violence,) = [trace for trace in fig.data if trace.name == "Violence"]
    lines = violence.hovertext[0].split("<br>")
    assert lines[0] == "<b>7 incidents here</b>"
    assert lines[1] == "Violence: 7"
    assert sum(line.startswith("A very long") for line in lines) == 5
    assert sum(line == "Point: Coordinates from the source" for line in lines) == 5
    assert lines[-1] == "+2 more"
    assert all(len(line) <= 40 or " " not in line for line in lines)


def test_the_hover_of_the_place_with_two_domains_counts_an_incident_in_both():
    fig = points_map(*map_frames(), config_theme(False), STYLE_URL, NUMBER_FONT)

    several = with_points(fig)[1].hovertext[0]
    assert several.split("<br>")[:3] == [
        "<b>2 incidents here</b>",
        "Air: 2",
        "Sabotage: 1",
    ]


def test_the_coverage_chart_draws_one_neutral_bar_per_source_up_to_the_end_of_its_last_day():
    bars = pd.DataFrame(
        {
            "Short name": ["A", "B"],
            "From": [date(2022, 1, 1), date(2023, 5, 2)],
            "To": [date(2025, 3, 4), date(2023, 5, 2)],
        }
    )

    fig = coverage_chart(bars)

    trace = fig.data[0]
    assert list(trace.y) == ["A", "B"]
    assert [pd.Timestamp(day).date() for day in trace.base] == [
        date(2022, 1, 1),
        date(2023, 5, 2),
    ]
    assert [int(width) // 86_400_000 for width in trace.x] == [1159, 1]
    assert trace.marker.color == charts.NEUTRAL
    assert fig.layout.dragmode is False


def test_the_domain_mix_counts_each_incident_once_in_each_domain_in_the_domain_colours():
    theme = config_theme(False)
    air, sabotage = list(theme.colors)[:2]
    in_domain = pd.DataFrame(
        {
            "cluster_id": ["a", "b", "b", "c"],
            "value": [sabotage, sabotage, air, sabotage],
        }
    )

    fig = charts.domain_mix_chart(in_domain, theme)

    bar = fig.data[0]
    assert list(bar.y) == [air, sabotage]
    assert list(bar.x) == [1, 3]
    assert list(bar.marker.color) == [theme.colors[air], theme.colors[sabotage]]


def test_the_domain_mix_draws_the_number_of_its_longest_bar_whole_past_the_axis():
    theme = config_theme(False)
    in_domain = pd.DataFrame(
        {"cluster_id": [str(i) for i in range(1248)], "value": next(iter(theme.colors))}
    )

    fig = charts.domain_mix_chart(in_domain, theme)

    assert list(fig.data[0].x) == [1248]
    assert fig.data[0].cliponaxis is False
    assert fig.layout.margin.r > 30


@pytest.mark.parametrize(
    ("lang", "label"), [("en", "1,328"), ("fr", "1\u202f328")], ids=["en", "fr"]
)
def test_the_domain_mix_writes_the_label_of_a_long_bar_with_the_mark_of_the_page(
    language, lang, label
):
    language(lang)
    theme = config_theme(False)
    in_domain = pd.DataFrame(
        {"cluster_id": [str(i) for i in range(1328)], "value": next(iter(theme.colors))}
    )

    fig = charts.domain_mix_chart(in_domain, theme)

    assert list(fig.data[0].text) == [label]


def test_the_countries_of_a_group_are_stacked_by_domain_largest_first_and_cut_at_top():
    theme = config_theme(False)
    air, sabotage = list(theme.colors)[:2]
    by_domain = pd.DataFrame(
        [
            ("DE", air, 2),
            ("DE", sabotage, 1),
            ("PL", air, 1),
            ("PL", sabotage, 3),
            ("FR", sabotage, 1),
        ],
        columns=["code", "domain", "events"],
    )
    by_country = pd.DataFrame({"code": ["DE", "PL", "FR"], "events": [2, 3, 1]})

    fig = charts.country_domain_chart(by_domain, by_country, theme, top=2)

    assert list(fig.data[0].y) == ["Poland", "Germany"]
    bars = {bar.name: dict(zip(bar.y, bar.x, strict=True)) for bar in fig.data}
    assert bars == {
        air: {"Germany": 2, "Poland": 1},
        sabotage: {"Germany": 1, "Poland": 3},
    }
    assert [bar.marker.color for bar in fig.data] == [
        theme.colors[air],
        theme.colors[sabotage],
    ]
    assert fig.layout.barmode == "stack"
    assert fig.layout.dragmode is False


def test_a_domain_of_the_countries_chart_with_no_colour_stops_it_with_a_key_error():
    with pytest.raises(KeyError, match="Unknown"):
        charts.country_domain_chart(
            *country_counts(("DE", "Unknown", 1)), config_theme(False), top=5
        )


def two_month_frame():
    return pd.DataFrame(
        {
            "line_date": pd.to_datetime(["2026-11-03", "2026-12-02", "2026-12-09"]),
            "value": ["Air", "Air", "Sabotage"],
        }
    )


def opacities(fig):
    """The opacity of each bar, by trace name then bar date."""
    return {
        trace.name: dict(
            zip(pd.to_datetime(trace.x), trace.marker.opacity, strict=True)
        )
        for trace in fig.data
    }


def test_the_bars_of_the_bin_of_the_data_date_are_half_opaque_in_each_domain_with_a_hover_line():
    fig = timeline_chart(
        two_month_frame(), config_theme(False), False, (), data_date="2026-12-17"
    )

    assert opacities(fig) == {
        "Air": {pd.Timestamp("2026-11-01"): 1, pd.Timestamp("2026-12-01"): 0.5},
        "Sabotage": {pd.Timestamp("2026-12-01"): 0.5},
    }
    line = "Counts up to 2026-12-17; the period is not over."
    air = next(trace for trace in fig.data if trace.name == "Air")
    assert [row[0] for row in air.customdata] == ["", f"<br>{line}"]
    assert "%{customdata[0]}<extra>" in air.hovertemplate


def test_the_hover_of_a_timeline_bar_names_its_bin_domain_and_count_and_the_scale_says_incidents():
    fig = timeline_chart(
        two_month_frame(), config_theme(False), False, (), data_date="2026-12-17"
    )

    for trace in fig.data:
        assert trace.hovertemplate == (
            "%{x}, %{fullData.name}: %{y}%{customdata[0]}<extra></extra>"
        )
    assert fig.layout.yaxis.title.text == "Incidents"


@pytest.mark.parametrize("data_date", ["", "2027-02-10"])
def test_every_bar_stays_full_with_no_date_or_a_date_after_the_last_bar(data_date):
    fig = timeline_chart(
        two_month_frame(), config_theme(False), False, (), data_date=data_date
    )

    assert all(
        trace.marker.opacity is None or set(trace.marker.opacity) == {1}
        for trace in fig.data
    )
    assert all("Counts up to" not in str(trace.customdata) for trace in fig.data)


@pytest.mark.parametrize("dark", [False, True])
def test_each_stop_label_takes_box_and_text_colour_from_the_theme(dark):
    theme = config_theme(dark)
    marks = (
        ("Leiden", pd.Timestamp("2026-11-15")),
        ("Other", pd.Timestamp("2026-12-15")),
    )

    fig = timeline_chart(two_month_frame(), theme, False, marks)

    assert [note.text for note in fig.layout.annotations] == [
        "Leiden ends",
        "Other ends",
    ]
    assert [note.bgcolor for note in fig.layout.annotations] == [theme.surface] * 2
    assert [note.font.color for note in fig.layout.annotations] == [theme.ink] * 2


@pytest.mark.parametrize(
    ("weekly", "bins"),
    [
        (True, ("2026-11-02", "2026-12-07")),
        (False, ("2026-11-01", "2026-12-01")),
    ],
    ids=["weekly", "monthly"],
)
def test_the_bins_of_a_selection_are_the_bins_of_its_earliest_and_latest_incident(
    weekly, bins
):
    dates = pd.Series(pd.to_datetime(["2026-12-09", "2026-11-04", "2026-11-20"]))

    assert charts.timeline_bins(dates, weekly) == tuple(map(pd.Timestamp, bins))


def test_a_selection_with_no_date_has_no_bins():
    assert charts.timeline_bins(pd.Series([], dtype="datetime64[ns]"), True) is None


def weekly_bars(count, start="2026-09-28"):
    """One incident in each of `count` weeks, from the Monday `start`."""
    first = pd.Timestamp(start)
    days = [first + pd.Timedelta(weeks=week, days=2) for week in range(count)]
    return pd.DataFrame({"line_date": days, "value": "Air"})


def monthly_bars(count):
    """One incident in each of `count` months, from July 2025."""
    days = [
        pd.Timestamp("2025-07-10") + pd.DateOffset(months=month)
        for month in range(count)
    ]
    return pd.DataFrame({"line_date": days, "value": "Air"})


@pytest.mark.parametrize(
    ("bins", "first", "last"),
    [
        (None, "2026-09-28", "2026-10-12"),
        (("2026-09-14", "2026-10-26"), "2026-09-14", "2026-10-26"),
    ],
    ids=["its-own-bars", "the-bins-of-a-wider-selection"],
)
def test_a_timeline_ranges_over_the_whole_first_and_last_bars(bins, first, last):
    shared = bins and tuple(map(pd.Timestamp, bins))
    half_bin = pd.Timedelta(days=3.5)

    xaxis = timeline_chart(
        weekly_bars(3), config_theme(False), True, (), bins=shared
    ).layout.xaxis

    assert tuple(pd.Timestamp(x) for x in xaxis.range) == (
        pd.Timestamp(first) - half_bin,
        pd.Timestamp(last) + half_bin,
    )


WEEK_MS = 604_800_000


@pytest.mark.parametrize(
    ("weeks", "step_ms"),
    [
        (5, WEEK_MS),
        (6, 2 * WEEK_MS),
        (10, 2 * WEEK_MS),
        (11, 3 * WEEK_MS),
        (14, 3 * WEEK_MS),
    ],
)
def test_weekly_labels_start_on_the_first_monday_and_step_by_the_weeks_that_fit(
    weeks, step_ms
):
    xaxis = timeline_chart(
        weekly_bars(weeks), config_theme(False), True, ()
    ).layout.xaxis

    assert pd.Timestamp(xaxis.tick0) == pd.Timestamp("2026-09-28")
    assert xaxis.dtick == step_ms


@pytest.mark.parametrize(
    ("months", "step"),
    [(7, "M1"), (8, "M2"), (14, "M2"), (15, None)],
)
def test_monthly_labels_are_months_and_a_range_above_14_months_stays_automatic(
    months, step
):
    xaxis = timeline_chart(
        monthly_bars(months), config_theme(False), False, ()
    ).layout.xaxis

    assert xaxis.dtick == step
    assert xaxis.tick0 == (None if step is None else pd.Timestamp("2025-07-01"))


@pytest.mark.parametrize(
    ("weekly", "first_bin"),
    [(True, "2026-11-23"), (False, "2026-11-01")],
    ids=["weekly", "monthly"],
)
def test_labels_start_on_a_bin_when_a_source_stops_before_the_first_bar(
    weekly, first_bin
):
    frame = pd.DataFrame({"line_date": pd.to_datetime(["2026-12-16"]), "value": "Air"})
    line = stop_mark(pd.Timestamp("2026-11-25"), weekly)

    xaxis = timeline_chart(
        frame, config_theme(False), weekly, (("CEDB", line),)
    ).layout.xaxis

    assert pd.Timestamp(xaxis.tick0) == pd.Timestamp(first_bin)


@pytest.mark.parametrize(
    ("stopped", "anchor", "shift"),
    [("2026-09-30", "left", 4), ("2026-11-04", "right", -4)],
    ids=["line-in-the-left-half", "line-in-the-right-half"],
)
def test_the_text_of_a_stop_line_is_on_the_side_of_the_line_that_has_more_room(
    stopped, anchor, shift
):
    line = stop_mark(pd.Timestamp(stopped), True)

    fig = timeline_chart(weekly_bars(6), config_theme(False), True, (("CEDB", line),))

    note = fig.layout.annotations[0]
    assert (note.xanchor, note.xshift) == (anchor, shift)


@pytest.mark.parametrize("weekly", [True, False], ids=["weekly", "monthly"])
def test_the_range_holds_the_line_of_a_source_that_stops_in_the_bin_of_the_last_bar(
    weekly,
):
    days = pd.to_datetime(["2026-08-19", "2026-10-28"])
    frame = pd.DataFrame({"line_date": days, "value": "Air"})
    line = stop_mark(days[1], weekly)

    xaxis = timeline_chart(
        frame, config_theme(False), weekly, (("CEDB", line),)
    ).layout.xaxis

    low, high = (pd.Timestamp(x) for x in xaxis.range)
    assert low < line < high


@pytest.mark.parametrize("weeks", [6, 80], ids=["short", "long"])
def test_the_count_axis_ends_below_the_stop_texts_and_fits_the_bars_as_with_no_text(
    weeks,
):
    busy = pd.concat([weekly_bars(weeks)] * 6)
    line = stop_mark(pd.Timestamp("2026-09-30"), True)
    names = ("CEDB", "Leiden", "Other")

    marked, plain = (
        timeline_chart(busy, config_theme(False), True, marks).layout
        for marks in (tuple((name, line) for name in names), ())
    )

    assert marked.yaxis.domain[1] < min(note.y for note in marked.annotations)
    assert marked.yaxis.range is None
    assert marked.yaxis.autorangeoptions == plain.yaxis.autorangeoptions


def test_the_room_for_stop_texts_grows_with_their_number():
    busy = pd.concat([monthly_bars(30)] * 6)
    line = stop_mark(pd.Timestamp("2026-06-04"), False)

    tops = [
        timeline_chart(
            busy, config_theme(False), False, (("CEDB", line),) * texts
        ).layout.yaxis.domain[1]
        for texts in (0, 1, 2, 3)
    ]

    assert tops[0] == 1
    assert tops[0] > tops[1] > tops[2] > tops[3]


def test_a_long_monthly_timeline_puts_the_stop_text_on_the_right_of_the_line():
    line = stop_mark(pd.Timestamp("2026-06-04"), False)

    fig = timeline_chart(
        monthly_bars(30), config_theme(False), False, (("CEDB", line),)
    )

    note = fig.layout.annotations[0]
    assert (note.xanchor, note.xshift) == ("left", 4)


def incidents_in(domain, count):
    return pd.DataFrame({"cluster_id": [str(i) for i in range(count)], "value": domain})


def count_axes(count, with_other_domain=False):
    """The count axis of each of the four charts, for `count` incidents.

    With `with_other_domain`, every incident is in a second domain too,
    so a country bar stacks two segments.
    """
    theme = config_theme(False)
    air, sabotage = list(theme.colors)[:2]
    in_domain = incidents_in(air, count)
    lines = [("DE", air, count)]
    only = [("DE", air, count, 0)]
    if with_other_domain:
        in_domain = pd.concat([in_domain, incidents_in(sabotage, count)])
        lines.append(("DE", sabotage, count))
        only.append(("DE", sabotage, count, 0))
    by_domain, _ = country_counts(*lines)
    by_country = pd.DataFrame({"code": ["DE"], "events": [count]})
    timeline = in_domain.assign(
        line_date=pd.Timestamp("2026-12-02"), cluster_id=range(len(in_domain))
    )
    return {
        "timeline": timeline_chart(timeline, theme, True, ()).layout.yaxis,
        "mix": charts.domain_mix_chart(in_domain, theme).layout.xaxis,
        "countries": charts.country_domain_chart(
            by_domain, by_country, theme, top=1
        ).layout.xaxis,
        "only": country_only_chart(bars_counts(*only), theme, 1).layout.xaxis,
    }


def whole_number_axes(count, with_other_domain=False):
    """The tick step and the least span of each count axis."""
    axes = count_axes(count, with_other_domain)
    return {
        name: (axis.dtick, axis.autorangeoptions.include) for name, axis in axes.items()
    }


@pytest.mark.parametrize(
    ("count", "setting"),
    [(5, (1, None)), (6, (None, 5))],
    ids=["five-every-whole-number", "six-spans-zero-to-five-at-least"],
)
def test_the_count_axis_of_each_chart_keeps_whole_ticks_for_every_fit_of_the_legend(
    count, setting
):
    assert whole_number_axes(count) == dict.fromkeys(
        ("timeline", "mix", "countries", "only"), setting
    )


@pytest.mark.parametrize("count", [5, 6], ids=["five", "six"])
def test_each_count_axis_groups_four_digit_counts_with_the_mark_of_the_page(count):
    assert [a.separatethousands for a in count_axes(count).values()] == [True] * 4


def test_the_stacked_total_decides_the_ticks_of_the_stacked_charts():
    assert whole_number_axes(3, with_other_domain=True) == {
        "timeline": (None, 5),
        "mix": (1, None),
        "countries": (None, 5),
        "only": (None, 5),
    }


def test_a_count_axis_sets_no_fixed_range_so_the_legend_refits_it():
    axes = count_axes(9)

    assert [(a.range, a.autorange) for a in axes.values()] == [(None, None)] * 4


def test_the_legend_of_the_country_bars_keeps_its_click_and_double_click():
    fig = country_only_chart(bars_counts(("DE", "Air", 9, 0)), config_theme(False), 1)

    assert fig.layout.legend.itemclick is None
    assert fig.layout.legend.itemdoubleclick is None


def test_the_legend_of_the_countries_chart_keeps_the_order_of_the_segments():
    fig = charts.country_domain_chart(
        *country_counts(("DE", "Air", 1)), config_theme(False), top=1
    )

    assert fig.layout.legend.traceorder == "normal"


def test_the_domain_bars_leave_about_half_a_slot_between_them():
    fig = charts.domain_mix_chart(incidents_in("Air", 1), config_theme(False))

    assert fig.layout.bargap == 0.45


def test_the_hover_is_built_once_for_each_place_not_for_each_point(monkeypatch):
    located, _ = map_frames(["d"])
    located["lat"] = [50.0, 50.0, 50.0, 50.0045]
    located["lon"] = 8.0
    in_domain = pd.DataFrame({"cluster_id": ["a", "b", "c", "d"], "value": ["Air"] * 4})
    built = []
    real = charts.place_hover
    monkeypatch.setattr(charts, "place_hover", lambda p: built.append(p) or real(p))

    (trace,) = with_points(
        points_map(located, in_domain, config_theme(False), STYLE_URL, NUMBER_FONT)
    )

    assert len(trace.hovertext) == 4
    assert len(built) == 2


def test_on_a_french_page_the_countries_of_one_total_are_in_french_name_order(language):
    language("fr")
    theme = config_theme(False)
    air = next(iter(theme.colors))

    fig = charts.country_domain_chart(
        *country_counts(("CH", air, 1), ("SE", air, 1), ("VA", air, 1)), theme, top=3
    )

    assert list(fig.data[0].y) == ["État de la Cité du Vatican", "Suède", "Suisse"]


FIRST_LINE = "Counts from {date}; the period starts inside this bin."
OPEN_LINE = "Counts up to {date}; the period is not over."


def marked_bins(fig):
    """The hover lines of each bar that is drawn lighter, by trace name then bar date."""
    return {
        trace.name: {}
        if trace.marker.opacity is None
        else {
            pd.Timestamp(x): row[0]
            for x, opacity, row in zip(
                trace.x, trace.marker.opacity, trace.customdata, strict=True
            )
            if opacity == 0.5
        }
        for trace in fig.data
    }


@pytest.mark.parametrize(
    ("weekly", "first_day", "data_date", "expected"),
    [
        pytest.param(
            False,
            "2026-11-03",
            "",
            {
                "Air": {
                    pd.Timestamp("2026-11-01"): "<br>"
                    + FIRST_LINE.format(date="2026-11-03")
                }
            },
            id="monthly-bin-starting-inside-the-month",
        ),
        pytest.param(
            True,
            "2026-11-03",
            "",
            {
                "Air": {
                    pd.Timestamp("2026-11-02"): "<br>"
                    + FIRST_LINE.format(date="2026-11-03")
                }
            },
            id="weekly-bin-starting-after-its-monday",
        ),
        pytest.param(False, "2026-11-01", "", {"Air": {}}, id="whole-month"),
        pytest.param(
            False,
            "2026-12-02",
            "2026-12-17",
            {
                "Air": {
                    pd.Timestamp("2026-12-01"): "<br>"
                    + FIRST_LINE.format(date="2026-12-02")
                    + "<br>"
                    + OPEN_LINE.format(date="2026-12-17")
                },
                "Sabotage": {
                    pd.Timestamp("2026-12-01"): "<br>"
                    + FIRST_LINE.format(date="2026-12-02")
                    + "<br>"
                    + OPEN_LINE.format(date="2026-12-17")
                },
            },
            id="first-bin-that-is-also-the-open-bin",
        ),
    ],
)
def test_the_chart_marks_the_bin_of_the_first_covered_day_only_when_it_is_short_and_drawn(
    weekly, first_day, data_date, expected
):
    fig = timeline_chart(
        two_month_frame(),
        config_theme(False),
        weekly,
        (),
        data_date=data_date,
        first_day=first_day,
    )

    found = marked_bins(fig)
    for name, bars in expected.items():
        assert found.get(name, {}) == bars


def test_marking_the_first_bin_leaves_every_bar_height_as_it_was():
    plain = timeline_chart(two_month_frame(), config_theme(False), False, ())
    marked = timeline_chart(
        two_month_frame(), config_theme(False), False, (), first_day="2026-11-03"
    )

    def heights(fig):
        return {
            (trace.name, pd.Timestamp(x)): y
            for trace in fig.data
            for x, y in zip(trace.x, trace.y, strict=True)
        }

    assert heights(marked) == heights(plain)


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_streamlit_template_has_the_font_the_backgrounds_and_the_grid_of_its_theme(
    dark,
):
    colours = config_colours(dark)
    text = colours["textColor"]
    red, green, blue = (int(text[i : i + 2], 16) for i in (1, 3, 5))

    layout = charts.streamlit_template(
        colours["backgroundColor"], text, colours["borderColor"], "Body", "Heading"
    ).layout

    assert layout.font.family == "Body"
    assert layout.title.font.family == "Heading"
    assert layout.paper_bgcolor == layout.plot_bgcolor == colours["backgroundColor"]
    assert layout.hoverlabel.bgcolor == colours["backgroundColor"]
    assert layout.hoverlabel.bordercolor == colours["borderColor"]
    assert layout.yaxis.gridcolor == f"rgba({red}, {green}, {blue}, 0.1)"
    assert layout.font.color == f"rgba({red}, {green}, {blue}, 0.7)"
    assert layout.title.font.color == text
    assert layout.xaxis.showgrid is False


def test_the_buttons_of_one_chart_reach_3_to_1_on_the_page_of_both_themes_in_each_state():
    fig = go.Figure()

    charts.set_layout(fig, height=300)

    buttons = fig.layout.modebar
    ratios = [
        contrast(colour, config_colours(dark)["backgroundColor"])
        for colour in (buttons.color, buttons.activecolor)
        for dark in (False, True)
    ]
    assert min(ratios) >= 3


def test_a_value_that_a_figure_sets_wins_over_the_streamlit_template():
    template = charts.streamlit_template("#ffffff", "#000000", "#888888", "F", "F")
    fig = go.Figure(go.Bar(x=[1], y=[1]))
    charts.set_layout(fig, height=300, right=33)

    fig.update_layout(template=template)

    assert fig.layout.margin.r == 33
    assert fig.layout.margin.l == 0
    assert fig.layout.template.layout.plot_bgcolor == "#ffffff"


def test_the_streamlit_template_follows_the_pinned_streamlit_version():
    pinned = re.search(
        r'"streamlit==([\d.]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert pinned, "no streamlit== pin in pyproject.toml"

    assert pinned.group(1) == charts.STREAMLIT_LOOK_VERSION, (
        f"Streamlit is pinned to {pinned.group(1)} but charts.streamlit_template "
        f"copies {charts.STREAMLIT_LOOK_VERSION}: read streamlit_plotly_theme.py and "
        "CustomTheme.tsx of the new version again, change the template, then set "
        "STREAMLIT_LOOK_VERSION"
    )


def layer_of(counts, dark=False):
    """A layer of cells: the two counts and the days with data of each id."""
    rows = pd.DataFrame(
        [(cell, *values) for cell, values in counts.items()],
        columns=[
            "cell_id",
            "low_quality_count",
            "total_aircraft_count",
            "days_with_data",
        ],
    )
    style = read_style(basemap(dark, "en").style_file)
    return charts.GnssLayer(rows, "/small.geojson", "/larger.geojson", style)


def hover_trace(counts):
    theme = config_theme(False)
    return points_map(
        *every_colour_frames(theme), theme, STYLE_URL, NUMBER_FONT, layer_of(counts)
    ).data[0]


def share_and_counts(trace, cell):
    """What the hover of a cell reads: the two shares and the row of counts."""
    row = trace.locations.tolist().index(cell)
    shares = [round(float(values[row]), 3) for values in (trace.text, trace.hovertext)]
    return shares, trace.customdata[row].tolist()


@pytest.mark.parametrize("dark", [False, True])
def test_with_the_layer_the_style_holds_both_shapes_files_and_the_first_trace_is_not_visible(
    dark,
):
    theme = config_theme(dark)
    layer = layer_of({5: (0, 40, 30), 7: (1, 10, 2)}, dark)

    fig = points_map(*every_colour_frames(theme), theme, STYLE_URL, NUMBER_FONT, layer)

    sources = fig.layout.map.style["sources"]
    assert (sources["gnss-larger"]["data"], sources["gnss-small"]["data"]) == (
        "/larger.geojson",
        "/small.geojson",
    )
    hover, *events = fig.data
    assert (hover.type, hover.geojson) == ("choroplethmap", "/small.geojson")
    assert (hover.marker.opacity, hover.below) == (0, gnss_look.look(dark).below)
    assert len(events) == 9
    assert {(t.type, t.below) for t in events} == {("scattermap", "")}


def test_a_map_with_no_layer_has_no_layer_trace():
    theme = config_theme(False)

    fig = points_map(*every_colour_frames(theme), theme, STYLE_URL, NUMBER_FONT)

    assert {t.type for t in fig.data} == {"scattermap"}


def test_the_hover_gives_the_counts_and_days_of_a_cell_then_the_sums_of_its_larger_cell():
    parents = gnss_coarse.coarse_of()
    first, second = np.flatnonzero(parents == parents[0])[:2].tolist()
    other = int(np.flatnonzero(parents != parents[0])[0])

    trace = hover_trace({first: (3, 100, 28), other: (9, 10, 5), second: (20, 900, 30)})

    assert trace.hovertemplate.removesuffix("<extra></extra>").split("<br>") == [
        "<b>GNSS cell of about 45 km</b>",
        "%{text:.1f}% of aircraft-hours with low navigation quality",
        "Aircraft-hours with low navigation quality: %{customdata[0]:,d}",
        "Aircraft-hours: %{customdata[1]:,d}",
        "Days with data: %{customdata[2]:,d}",
        "<b>Larger cell around it, about 120 km</b>",
        "%{hovertext:.1f}% of aircraft-hours with low navigation quality",
        "Aircraft-hours with low navigation quality: %{customdata[3]:,d}",
        "Aircraft-hours: %{customdata[4]:,d}",
    ]
    assert share_and_counts(trace, first) == ([3.0, 2.3], [3, 100, 28, 23, 1000])
    assert share_and_counts(trace, second) == ([2.2, 2.3], [20, 900, 30, 23, 1000])
    assert share_and_counts(trace, other) == ([90.0, 90.0], [9, 10, 5, 9, 10])


@pytest.mark.parametrize(
    ("low", "total", "shown"),
    [(1, 51, 1.9), (249, 2500, 9.9), (1, 50, 2.0), (1, 10, 10.0)],
    ids=["under_2", "under_10", "at_2", "at_10"],
)
def test_the_hover_share_is_cut_down_so_a_cell_under_a_bound_never_shows_it(
    low, total, shown
):
    trace = hover_trace({1: (low, total, 3)})

    assert trace.text.tolist() == [pytest.approx(shown)]


def test_countries_map_config_points_plotly_to_an_outline_file_that_the_app_serves():
    folder_url = "/x/app/static/"
    config = charts.countries_map_config("/x/")
    geo = countries_map(counts_of(["BE"]), config_theme(False), "/f.geojson").layout.geo
    name = outline_name(geo.scope, geo.resolution)

    assert config["topojsonURL"].startswith(folder_url + "topojson-")
    assert config["topojsonURL"].endswith("/")
    served = STATIC_DIR / config["topojsonURL"].removeprefix(folder_url)
    assert (served / name).is_file()
