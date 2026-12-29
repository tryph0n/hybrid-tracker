"""What the Geography page shows about the GNSS layer: the period, the key, the legend and the warning.

This module decides whether the page can offer the layer and writes its texts. It
has no Streamlit code: `src/app/where.py` draws the toggle and calls it.
"""

import datetime
import functools
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from tracker import gnss_cells
from tracker.display import formats, gnss_look
from tracker.display.i18n import gettext
from tracker.paths import STATIC_DIR
from tracker.periods import period_code
from tracker.sources import SOURCES

logger = logging.getLogger(__name__)


class ShapesNames(NamedTuple):
    """The names of the two shapes files, one for each size of cell."""

    small: str
    """The file of the cells of about 45 km."""

    larger: str
    """The file of the cells of about 120 km."""


@dataclass(frozen=True)
class LayerPeriod:
    """The layer of the selected period, ready for the page."""

    period: str
    """The code of the period, such as `30d`."""

    rows: pd.DataFrame
    """The rows of the period, one for each cell."""

    first_day: datetime.date
    """The first day of the period that the layer covers."""

    last_day: datetime.date
    """The last day that the layer covers."""

    shapes: ShapesNames
    """The names of the shapes files in `src/static/`."""


@functools.cache
def shapes_names(static_dir: Path) -> ShapesNames | None:
    """The names of the shapes files, or None when one is not in the static folder.

    Without the small shapes the map loses its incidents, and without the larger
    ones the opening view has no cell, so the page offers the layer only with both.
    The check runs once for each folder: a missing file is logged once.

    Args:
        static_dir: The folder of the static files of the app.
    """
    table = gnss_cells.read_table()
    names = ShapesNames(small=table["file"], larger=table["coarse_file"])
    missing = [name for name in names if not (static_dir / name).is_file()]
    for name in missing:
        logger.warning(
            "The shapes file %s is not in %s, the GNSS layer is not offered",
            name,
            static_dir,
        )
    return None if missing else names


def layer_period(layer: pd.DataFrame | None, days: int | None) -> LayerPeriod | None:
    """The layer of a period, or None when the page has no layer to offer.

    There is none when the layer file could not be read, when it has no row for
    the period, or when a shapes file is missing from the static folder.

    Args:
        layer: `Published.layer`, or None.
        days: The days of the selected period, or None for all time.
    """
    if layer is None:
        return None
    code = period_code(days)
    rows = layer.loc[layer["period"] == code]
    if rows.empty:
        return None
    shapes = shapes_names(STATIC_DIR)
    if shapes is None:
        return None
    return LayerPeriod(
        code,
        rows.reset_index(drop=True),
        pd.Timestamp(rows["first_day"].iloc[0]).date(),
        pd.Timestamp(rows["last_day"].iloc[0]).date(),
        shapes,
    )


def percent(value: float) -> str:
    """A bound as a text, for example `10%`."""
    return formats.percent_text(formats.decimal_text(f"{value:g}"))


class KeyEntry(NamedTuple):
    """One entry of the key above the map: a sign and its text."""

    text: str
    """What the sign means."""

    fill: str | None = None
    """The `rgba()` fill of the square of a level, or None for the outline."""

    outline: str | None = None
    """The `#rrggbb` colour of the outline of a marked cell, or None for a level."""


def level_lines() -> list[str]:
    """The three levels of the key with their bounds, from the lowest."""
    bounds = gnss_look.BOUNDS
    return [
        gettext("Low: under %(medium)s", medium=percent(bounds.medium)),
        gettext(
            "Medium: %(medium)s to under %(high)s",
            medium=percent(bounds.medium),
            high=percent(bounds.high),
        ),
        gettext("High: %(high)s or more", high=percent(bounds.high)),
    ]


def key_entries(dark: bool) -> list[KeyEntry]:
    """The entries of the key above the map: the three levels, then the strong outline.

    Args:
        dark: True for the dark theme, which has its own fills and outline.
    """
    entries = [
        KeyEntry(text, fill=gnss_look.fill_rgba(level, dark))
        for level, text in zip(gnss_look.LEVELS, level_lines(), strict=True)
    ]
    mark = gettext(
        "Strong outline: %(count)d aircraft-hours or fewer",
        count=gnss_look.THRESHOLD,
    )
    return [*entries, KeyEntry(mark, outline=gnss_look.look(dark).mark.color)]


def legend(period: LayerPeriod) -> str:
    """The text under the map as Markdown: the signal, the sizes, the mark and the source.

    The levels and the outline are in the key above the map (`key_entries`).

    Args:
        period: The layer of the selected period.
    """
    signal = gettext(
        "Share of aircraft-hours with low navigation quality in each cell, "
        "from %(first)s to %(last)s. The layer shows low navigation "
        "quality, not its cause: it may reflect interference or a fault in the "
        "equipment of an aircraft. An empty area means no data, not no interference.",
        first=formats.day_month_year(period.first_day),
        last=formats.day_month_year(period.last_day),
    )
    sizes = gettext(
        "Zoomed out, the map groups the cells of about 45 km into cells of about "
        "120 km. The share of a larger cell comes from the sum of its "
        "aircraft-hours, so a small zone of low navigation quality can disappear, "
        "and a larger cell can cover places with no data. Zoom in to see the "
        "smaller cells."
    )
    mark = gettext(
        "In a cell with a strong outline, one aircraft-hour with low navigation "
        "quality is enough to make the cell high."
    )
    return f"{signal}\n\n{sizes}\n\n{mark}\n\n{SOURCES['stanford'].citation}"


def warning(period: LayerPeriod, days: int) -> str:
    """The warning that the newest days of the layer may be incomplete, with their dates.

    Args:
        period: The layer of the selected period.
        days: The number of newest days that the source can still change, which the
            data run reads again (`tracker.sources.stanford.RECHECK_DAYS`).
    """
    first = period.last_day - datetime.timedelta(days=days - 1)
    return gettext(
        "The data of the last %(count)d days, from %(first)s to %(last)s, may be "
        "incomplete: the source can still change them.",
        count=days,
        first=formats.day_month_year(first),
        last=formats.day_month_year(period.last_day),
    )
