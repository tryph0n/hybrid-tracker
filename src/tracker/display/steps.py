"""The steps that turn the shown tables into the inputs of the timeline and the map.

The Overview, the Geography page and the static front page all call these steps,
so the two front ends cannot drift. A step returns plain values (texts, tables and
the inputs of the chart functions); each caller draws them, with Streamlit calls
in the dashboard and HTML in the page. This module has no Streamlit code.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

from tracker.display.basemap import Basemap, basemap
from tracker.display.labels import SHOWN_NAMES
from tracker.display.texts import (
    ChartNotes,
    approximate_help,
    map_notes,
    no_coordinates_note,
)
from tracker.display.views import (
    CoordinateCoverage,
    Shown,
    SourceStop,
    has_point,
    is_weekly,
    stop_marks,
)


@dataclass(frozen=True)
class TimelineInputs:
    """What the timeline chart and its title and notes take from the filters."""

    weekly: bool
    """True for weekly bins, False for monthly bins."""

    marks: tuple[tuple[str, pd.Timestamp], ...]
    """The short name and the line date of each source that stops inside the period."""


def timeline_inputs(days: int | None, stops: Sequence[SourceStop]) -> TimelineInputs:
    """Choose the bins of the timeline and mark the sources that stop.

    Args:
        days: The period of the filters in days, None for all the data.
        stops: The sources that stop before the end of the period.
    """
    weekly = is_weekly(days)
    return TimelineInputs(weekly, stop_marks(stops, weekly))


@dataclass(frozen=True)
class MapInputs:
    """What the points map and the text around it take from the shown tables."""

    located: pd.DataFrame
    """The incident lines with a point."""

    none_note: str | None
    """The note to show in place of the map when no line has a point, else None."""

    base: Basemap
    """The basemap of the theme and the language."""

    approximate: str
    """The help on approximate dates, shown under the map."""

    notes: ChartNotes
    """The help blocks under the map."""


def map_inputs(
    shown: Shown,
    coverage: CoordinateCoverage,
    dark: bool,
    language: str,
    data_page: bool = True,
) -> MapInputs:
    """Find the located lines and the texts of the points map.

    Args:
        shown: The tables of the filter state.
        coverage: The sources of `shown.listed` with and without coordinates.
        dark: True for the dark theme.
        language: The language code of the page.
        data_page: False for the front page, whose map help names no list and no filter.
    """
    located = shown.lines[has_point(shown.lines)]
    without = [SHOWN_NAMES[name] for name in coverage.sources_without]
    note = no_coordinates_note(without) if located.empty else None
    notes = map_notes(
        [SHOWN_NAMES[name] for name in coverage.sources_with], without, data_page
    )
    return MapInputs(located, note, basemap(dark, language), approximate_help(), notes)
