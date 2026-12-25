"""The levels, the mark and the look of the GNSS interference layer.

The layer file holds the share of each cell and its two counts, not its level: the
bounds, the threshold of the mark and the colours of each theme live here, so a
new palette, new bounds or a new basemap style change this module and no file of
the dataset. The module has no Streamlit code and no plotly code.
"""

from dataclasses import dataclass
from typing import Literal

Level = Literal["low", "medium", "high"]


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


def cell_class(
    low_quality_count: int, total_aircraft_count: int, bounds: Bounds = BOUNDS
) -> tuple[Level, bool]:
    """The level and the mark of a cell, from its two counts.

    Args:
        low_quality_count: The aircraft-hours with low navigation quality.
        total_aircraft_count: All the aircraft-hours of the cell, above 0.
        bounds: The bounds of the levels; the threshold of the mark comes from them.

    Returns:
        The level, and True when the cell has few aircraft-hours and gets the mark.
    """
    scaled = low_quality_count * 100
    if scaled >= bounds.high * total_aircraft_count:
        level: Level = "high"
    elif scaled >= bounds.medium * total_aircraft_count:
        level = "medium"
    else:
        level = "low"
    return level, total_aircraft_count <= bounds.threshold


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
