"""The levels, the mark and the look of the GNSS interference layer.

The layer file holds the share of each cell and its two counts, not its level: the
bounds, the threshold of the mark and the colours of each theme live here, so a
new palette, new bounds or a new basemap style change this module and no file of
the dataset. The module has no Streamlit code and no plotly code.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

Level = Literal["low", "medium", "high"]

LEVELS: tuple[Level, ...] = ("low", "medium", "high")
"""The levels from the lowest share, in the order of the `z` values and the colour scale."""


@dataclass(frozen=True)
class Bounds:
    """The bounds of the levels, as a percentage of aircraft-hours with low quality."""

    medium: float
    """The share from which a cell is medium."""

    high: float
    """The share from which a cell is high."""

    @property
    def threshold(self) -> int:
        """The most aircraft-hours for which one with low quality makes a cell high.

        It is the largest T for which 1 / T is at or above the high bound, so a
        cell with T at or under it is never medium.
        """
        return int(100 // self.high)


BOUNDS = Bounds(medium=2, high=10)
"""The bounds of the GPSJam map of the same signal: under 2%, 2% to under 10%, 10% and more."""

THRESHOLD = BOUNDS.threshold
"""The aircraft-hours at or under which a cell gets the mark: 10 for a high bound of 10%."""


def cell_levels(
    low_quality_count: npt.ArrayLike,
    total_aircraft_count: npt.ArrayLike,
    bounds: Bounds = BOUNDS,
) -> tuple[npt.NDArray[np.int8], npt.NDArray[np.bool_]]:
    """The level and the mark of each cell, from its two counts.

    The one place of the rule: `cell_class` is its form for one cell. The counts are
    compared with whole numbers, so a count at a bound falls on the right side.

    Args:
        low_quality_count: The aircraft-hours with low navigation quality of each cell.
        total_aircraft_count: All the aircraft-hours of each cell, above 0.
        bounds: The bounds of the levels; the threshold of the mark comes from them.

    Returns:
        The index of the level in `LEVELS` and the mark (True when the cell has
        few aircraft-hours), one for each cell.
    """
    low = np.asarray(low_quality_count, dtype=np.int64) * 100
    total = np.asarray(total_aircraft_count, dtype=np.int64)
    codes = (low >= bounds.medium * total).astype(np.int8) + (
        low >= bounds.high * total
    ).astype(np.int8)
    return codes, total <= bounds.threshold


def cell_class(
    low_quality_count: int, total_aircraft_count: int, bounds: Bounds = BOUNDS
) -> tuple[Level, bool]:
    """The level and the mark of one cell, from its two counts (see `cell_levels`)."""
    codes, marked = cell_levels([low_quality_count], [total_aircraft_count], bounds)
    return LEVELS[int(codes[0])], bool(marked[0])


@dataclass(frozen=True)
class Outline:
    """The outline of a cell."""

    color: str
    width: float


@dataclass(frozen=True)
class Look:
    """The look of the layer in one theme."""

    fills: dict[Level, str]
    """The `#rrggbb` fill of each level."""

    alpha: float
    """The alpha of the fills, given in the `rgba` colours of the colour scale."""

    plain: Outline
    """The outline of a cell with no mark."""

    mark: Outline
    """The outline of a cell with the mark."""

    below: str
    """The id of the basemap layer under which the cells are drawn."""


LIGHT = Look(
    fills={"low": "#E7E5DC", "medium": "#CAC7BA", "high": "#918E82"},
    alpha=0.75,
    plain=Outline("#5B6578", 0.5),
    mark=Outline("#151513", 1.5),
    below="boundary_3",
)
DARK = Look(
    fills={"low": "#1E2530", "medium": "#3B4A63", "high": "#D8DEE9"},
    alpha=1.0,
    plain=Outline("#0C0C0C", 0),
    mark=Outline("#6E7687", 1.5),
    below="boundary_state",
)


def look(dark: bool) -> Look:
    """The look of the layer in the light or the dark theme."""
    return DARK if dark else LIGHT


def rgba(colour: str, opacity: float) -> str:
    """A `#rrggbb` colour with an opacity, as `rgba()`.

    Args:
        colour: A `#rrggbb` colour.
        opacity: The share of the colour that stays, 0 to 1.
    """
    red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red}, {green}, {blue}, {opacity})"


def fill_rgba(level: Level, dark: bool) -> str:
    """The `rgba()` fill of a level in the light or the dark theme.

    The one place that the colour scale of the map and the swatches of the legend
    take their fill from.
    """
    shown = look(dark)
    return rgba(shown.fills[level], shown.alpha)
