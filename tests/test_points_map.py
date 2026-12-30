"""The data that the points map sends to the browser (`app.points_map`)."""

import json

import pandas as pd
from colour_helpers import config_theme
from figure_helpers import POINTS_MAP, marker_count, points_map_data, points_map_figure
from streamlit.testing.v1 import AppTest
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    clear_streamlit_cache,
    fake_hub,
    run_map,
)
from test_charts import every_colour_frames, layer_of

from app.points_map import figure_text
from tracker.display.charts import points_map
from tracker.display.labels import DOMAIN_LABELS

STYLE_URL = "/app/static/basemap-light-en.json"


def traces_sent(located, in_domain, layer=None):
    """The traces that the browser reads, of a map in the language of the test."""
    fig = points_map(located, in_domain, config_theme(False), STYLE_URL, "Font", layer)
    return json.loads(figure_text(fig))["data"]


def test_the_traces_keep_their_uid_in_each_language_and_for_each_filter(
    marked_french_catalogue, language
):
    located, in_domain = every_colour_frames(config_theme(False))
    sent = traces_sent(located, in_domain)
    uids = [trace["uid"] for trace in sent]

    one_domain = traces_sent(located.head(1), in_domain.head(1))
    no_point = traces_sent(located.head(0), in_domain.head(0))
    with_layer = traces_sent(located, in_domain, layer_of({5: (0, 40, 30)}))
    language("fr")
    french = traces_sent(*every_colour_frames(config_theme(False)))

    assert len(set(uids)) == len(uids) == len(DOMAIN_LABELS) + 1
    assert [trace["uid"] for trace in one_domain] == uids
    assert [trace["uid"] for trace in no_point] == uids
    assert [trace["uid"] for trace in with_layer] == ["gnss-cells", *uids]
    assert [trace["uid"] for trace in french] == uids
    assert {t["name"] for t in french}.isdisjoint({t["name"] for t in sent})


def draw_map(fig):
    """The points map alone, in a page with no other element."""
    from app.points_map import draw_points_map
    from tracker.display.charts import chart_config

    draw_points_map(fig, config=chart_config(), alt="Map", countries=[])


def test_the_texts_of_the_script_are_in_the_language_of_the_page(
    marked_french_catalogue, language
):
    language("fr")
    fig = points_map(
        *every_colour_frames(config_theme(False)),
        config_theme(False),
        STYLE_URL,
        "Font",
    )

    at = AppTest.from_function(draw_map, args=(fig,)).run()

    assert not at.exception
    data = points_map_data(at)
    assert data["failure"].startswith("[fr] The map cannot be shown.")
    assert data["loading"] == "[fr] Loading the map"
    assert data["full_screen"] == {
        "open": "[fr] Full screen",
        "close": "[fr] Close full screen",
    }


def test_the_data_of_2000_incidents_stay_under_2_mb():
    count = 2_000
    per_place = [n if n < count // 2 else n // 5 * 5 for n in range(count)]
    located = pd.DataFrame(
        {
            "cluster_id": [f"cluster-{n}" for n in range(count)],
            "lat": [40.123456 + n / 100 for n in per_place],
            "lon": [8.123456 + n / 100 for n in per_place],
            "date": pd.date_range("2020-01-01", periods=count),
            "title": [
                f"Incident {n} " + "with a long title " * 5 for n in range(count)
            ],
            "place": "A town with a long name, United Kingdom",
            "date_precision": "day",
            "geo_precision": "exact",
            "category_label": "Critical infrastructure",
            "drone_presence_label": "Not confirmed",
            "attribution_label": "Attributed by an authority",
            "attributed_by_label": "Government of the country",
            "actor_names": "Russian Federation",
        }
    )
    in_domain = pd.DataFrame({"cluster_id": located["cluster_id"], "value": "Air"})
    fig = points_map(located, in_domain, config_theme(False), STYLE_URL, "Font")

    at = AppTest.from_function(draw_map, args=(fig,)).run()

    assert not at.exception
    (component,) = at.get(POINTS_MAP)
    assert marker_count(points_map_figure(at)) == count
    assert len(component.proto.json.encode()) < 2_000_000


def test_the_browser_gets_a_script_and_no_css_and_no_html(sample_data_dir):
    (component,) = run_map().get(POINTS_MAP)

    proto = component.proto
    assert proto.js_content or proto.js_source_path
    assert (proto.html_content, proto.css_content, proto.css_source_path) == (
        "",
        "",
        "",
    )


def test_the_map_has_no_button_that_uploads_it_or_selects_points(sample_data_dir):
    config = points_map_data(run_map())["config"]

    assert {"sendChartToCloud", "select2d", "lasso2d"} <= set(
        config["modeBarButtonsToRemove"]
    )
    assert config["displaylogo"] is False
