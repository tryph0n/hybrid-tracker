"""Read the charts of a page and the data of a Plotly trace, for the tests of the app and of the front page."""

import base64
import json
from typing import Any

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio
from streamlit.testing.v1 import AppTest

POINTS_MAP = "bidi_component"
"""The element type of the points map: the one component of the app."""


def decoded(values) -> list:
    """The values of a trace: Plotly 7 sends numeric arrays as base64."""
    if isinstance(values, dict):
        return np.frombuffer(
            base64.b64decode(values["bdata"]), dtype=values["dtype"]
        ).tolist()
    return list(values)


def points_map_data(at: AppTest) -> dict[str, Any]:
    """What the browser gets for the points map of the page."""
    (component,) = at.get(POINTS_MAP)
    return json.loads(component.proto.json)


def points_map_figure(at: AppTest) -> go.Figure:
    """The figure of the points map of the page."""
    return pio.from_json(points_map_data(at)["figure"])


def marker_count(fig: go.Figure) -> int:
    """The points of the points map, one for each incident.

    A colour with no incident has one point with no place, which is not counted.
    """
    return sum(
        lat is not None and not np.isnan(lat)
        for trace in fig.data
        for lat in decoded(trace.lat)
    )


def drawn_charts(at: AppTest) -> list[tuple[str, dict[str, Any]]]:
    """The figure, as a JSON text, and the config of each chart: the points map, then the others."""
    points = [json.loads(item.proto.json) for item in at.get(POINTS_MAP)]
    return [(data["figure"], data["config"]) for data in points] + [
        (item.proto.spec, json.loads(item.proto.config))
        for item in at.get("plotly_chart")
    ]
