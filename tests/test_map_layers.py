"""The list of the layers of the points map that the front page and the dashboard share."""

import pytest

from tracker.display import layers, site


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        pytest.param(["gnss"], ["gnss"], id="known"),
        pytest.param(["gnss", "gnss"], ["gnss"], id="repeated"),
        pytest.param(["nothing"], [], id="unknown"),
        pytest.param(["nothing", "gnss"], ["gnss"], id="unknown-next-to-known"),
        pytest.param([], [], id="none"),
    ],
)
def test_the_dashboard_accepts_only_the_names_of_the_list_once_each(values, expected):
    assert layers.requested(values) == expected


def test_a_layer_added_to_the_list_is_accepted_and_gets_a_link_on_the_front_page(
    monkeypatch,
):
    second = layers.Layer("second", "Second layer")
    monkeypatch.setattr(layers, "LAYERS", (*layers.LAYERS, second))
    monkeypatch.setattr(site, "LAYERS", layers.LAYERS)

    line = site.layers_line()

    assert layers.requested(["second"]) == ["second"]
    assert line.count("<a ") == 2
    assert "layer=second#points-map" in line
    assert ">Second layer</a>" in line
