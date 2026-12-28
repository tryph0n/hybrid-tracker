"""The GNSS cells as layers of the map style, one size of cell for each zoom.

Under `SWITCH_ZOOM` the map draws the larger cells, from it the small ones. The
browser switches alone, with the zoom limits of the layers of the MapLibre style:
the app gets no zoom from the browser, and a trace of Plotly has no zoom limit.
The colours, the outlines and the place of the layers come from `gnss_look`, so a
new look changes no line of this module. The module has no Streamlit code and no
plotly code.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from tracker.display import gnss_look

SWITCH_ZOOM = 3.5
"""The zoom from which the map draws the small cells: at 3 they are hard to aim at."""

PREPARE_ZOOM = 3
"""The zoom from which the small cells are in the map with opacity 0.

MapLibre cuts the cells of a source into tiles only when the zoom is inside the
limits of one of its layers. With no margin before `SWITCH_ZOOM`, the first zoom
past it shows a map with no cell until the tiles are ready.
"""


@dataclass(frozen=True)
class Cells:
    """The cells of one size: their data and where the browser gets their shapes."""

    rows: pd.DataFrame
    """The cells with data: `cell_id`, `low_quality_count` and `total_aircraft_count`."""

    shapes_url: str
    """The URL of the shapes file, whose features have the ids 0 to `count - 1`."""

    count: int
    """The number of shapes in the file, with those of the cells with no data."""


def with_cells(
    style: Mapping[str, Any], larger: Cells, small: Cells, dark: bool
) -> dict[str, Any]:
    """The style of a basemap with the cells of both sizes in it.

    The cells go just before the layer that `gnss_look.Look.below` names, so the
    layers from that one on stay above them.

    Args:
        style: The style of the basemap, as an object. It is not changed.
        larger: The cells to draw under `SWITCH_ZOOM`.
        small: The cells to draw from `SWITCH_ZOOM`.
        dark: True for the dark theme.

    Returns:
        A new style, which shares the parts of the basemap with `style`.
    """
    shown = ["step", ["zoom"], 0, SWITCH_ZOOM, 1]
    layers = [
        *_layers("gnss-larger", larger, dark, {"maxzoom": SWITCH_ZOOM}, 1),
        *_layers("gnss-small", small, dark, {"minzoom": PREPARE_ZOOM}, shown),
    ]
    base = style["layers"]
    place = [layer["id"] for layer in base].index(gnss_look.look(dark).below)
    return {
        **style,
        "sources": {
            **style["sources"],
            "gnss-larger": {"type": "geojson", "data": larger.shapes_url},
            "gnss-small": {"type": "geojson", "data": small.shapes_url},
        },
        "layers": [*base[:place], *layers, *base[place:]],
    }


def _layers(
    source: str,
    cells: Cells,
    dark: bool,
    limits: dict[str, float],
    opacity: float | list[Any],
) -> list[dict[str, Any]]:
    """The layers of one size: the fills, the plain outlines, then the marks.

    An expression lists only the cells that differ from the most common case, which
    keeps the figure small. A cell with no data has no row, so a filter names it:
    without it, the cell would get the fill of the lowest level.
    """
    look = gnss_look.look(dark)
    ids = cells.rows["cell_id"].to_numpy()
    codes, marked = gnss_look.cell_levels(
        cells.rows["low_quality_count"], cells.rows["total_aircraft_count"]
    )
    empty = np.setdiff1d(np.arange(cells.count), ids)
    lowest, *higher = [
        (ids[codes == code], gnss_look.fill_rgba(level, dark))
        for code, level in enumerate(gnss_look.LEVELS)
    ]
    common = {"source": source, **limits}
    layers = [
        {
            "id": f"{source}-fill",
            "type": "fill",
            **common,
            "filter": _match([(empty, False)], True),
            "paint": {
                "fill-color": _match(higher, lowest[1]),
                "fill-opacity": opacity,
            },
        }
    ]
    for name, outline, keep in (
        ("plain", look.plain, _match([(np.union1d(empty, ids[marked]), False)], True)),
        ("mark", look.mark, _match([(ids[marked], True)], False)),
    ):
        if outline.width:
            layers.append(
                {
                    "id": f"{source}-{name}",
                    "type": "line",
                    **common,
                    "filter": keep,
                    "paint": {
                        "line-color": outline.color,
                        "line-width": outline.width,
                        "line-opacity": opacity,
                    },
                }
            )
    return layers


def _match(cases: list[tuple[npt.NDArray[Any], Any]], other: Any) -> Any:
    """A `match` expression on the id of a cell, or `other` when no case has an id.

    MapLibre refuses a `match` with an empty list of ids or with no case.

    Args:
        cases: The ids of each case and its value.
        other: The value of every other cell.
    """
    parts = [part for ids, value in cases if ids.size for part in (ids.tolist(), value)]
    return ["match", ["id"], *parts, other] if parts else other
