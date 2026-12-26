"""Read the data of a Plotly trace, for the tests of the app and of the front page."""

import base64

import numpy as np


def decoded(values) -> list:
    """The values of a trace: Plotly 7 sends numeric arrays as base64."""
    if isinstance(values, dict):
        return np.frombuffer(
            base64.b64decode(values["bdata"]), dtype=values["dtype"]
        ).tolist()
    return list(values)
