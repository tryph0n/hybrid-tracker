"""Read the data of a Plotly trace, for the tests of the app and of the front page."""

import base64

import numpy as np
import plotly.graph_objects as go


def decoded(values) -> list:
    """The values of a trace: Plotly 7 sends numeric arrays as base64."""
    if isinstance(values, dict):
        return np.frombuffer(
            base64.b64decode(values["bdata"]), dtype=values["dtype"]
        ).tolist()
    return list(values)


def marker_count(fig: go.Figure) -> int:
    """The points of the points map, one for each incident.

    A colour with no incident has one point with no place, which is not counted.
    """
    return sum(
        lat is not None and not np.isnan(lat)
        for trace in fig.data
        for lat in decoded(trace.lat)
    )
