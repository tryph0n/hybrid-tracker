"""Texts of the dashboard that the page shows beside its tables and charts.

The builders here return the notes, the help texts and the lines that say where
each incident is shown, from the counts that `tracker.display.views` computes. They
read `WhereSplit` and the other counts from that module, which imports nothing
from this one. This module has no Streamlit code.
"""

import string
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from tracker.display import formats
from tracker.display.i18n import gettext, lazy_gettext, ngettext
from tracker.display.labels import (
    DOMAIN_LABELS,
    SHOWN_NAMES,
    SOURCE_NAMES,
    country_name,
    translated,
)
from tracker.display.pages import COORDINATE_SOURCES_HEADING
from tracker.display.views import (
    APPROXIMATE_MARK,
    CountryOnly,
    DomainNote,
    PlaceCode,
    Shown,
    SourceStop,
    WherePart,
    WhereSplit,
    before_scope,
    count_by_country,
    country_bars,
    last_fetch,
    open_bin_date,
    partial_first_bin_date,
    sort_by_name,
)
from tracker.schema import COARSE_PRECISIONS, EUROPEAN_STATES, SCOPE_START
from tracker.sources import SOURCES

SITE_NAME = "Europe Hybrid Incidents Tracker"
"""The name of the site, a proper name that stays English on a French page: the heading of the Overview and the end of each document title."""

TILE_LABELS = {
    "Incidents": lazy_gettext("Incidents"),
    "Last 30 days": lazy_gettext("Last 30 days"),
    "Countries": lazy_gettext("Countries affected"),
    "Officially attributed": lazy_gettext("Officially attributed"),
}
"""The shown label of each figure, by the code that `tile_helps` uses as its key."""

LICENCE_LINE = lazy_gettext("Code: Apache 2.0. Data: CC BY 4.0 and CC BY-NC 4.0.")
"""The licence line of the footer of the dashboard and of the front page."""

COUNTRIES_HELP = lazy_gettext(
    "States of the European list of the data scope (%(count)d states) that the "
    "selected incidents name.",
    count=len(EUROPEAN_STATES),
)

_ESCAPES = str.maketrans({mark: f"\\{mark}" for mark in string.punctuation})


def as_written(text: str) -> str:
    """Escape a stored text so that Markdown shows it as written.

    A backslash before an ASCII punctuation mark shows the mark itself (CommonMark).
    That also stops the emphasis marks, the Streamlit directive colon and `$`.

    Limit: in Streamlit 1.68, some replacements run after the Markdown parse, so a
    backslash cannot stop them: the space-delimited `--`, `->`, `<-`, `<->`, `>=`,
    `<=` and `~=` become typographic marks, `:material_<name>:` becomes an icon and
    `:streamlit:` the logo. No published value holds one. A word joiner would stop
    them but adds an invisible character to copied text, so it is not used.

    Args:
        text: A value that a source records.
    """
    return text.translate(_ESCAPES)


def left_out_note(left_out: pd.DataFrame, weekly: bool) -> str:
    """Say how many incidents the bars leave out, and why. Empty when none.

    Args:
        left_out: The left-out memberships, from `split_timeline`.
        weekly: True for weekly bins, False for monthly bins.
    """
    incidents = left_out.drop_duplicates("cluster_id")
    early = before_scope(incidents["line_date"])
    return " ".join(
        part
        for part in (
            coarse_date_note(incidents[~early], weekly),
            before_scope_note(incidents[early]),
        )
        if part
    )


def before_scope_note(incidents: pd.DataFrame) -> str:
    """Say how many incidents start before the scope and are left out of the bars.

    Args:
        incidents: One row for each incident that starts before `SCOPE_START`.
    """
    count = len(incidents)
    if not count:
        return ""
    years = incidents["line_date"].dt.year.value_counts().sort_index()
    return ngettext(
        "%(number)s incident of this selection is left out of the bars, because "
        "it starts before %(start)s, the first day that the tracker covers "
        "(%(years)s). It still counts in the totals.",
        "%(number)s incidents of this selection are left out of the bars, because "
        "they start before %(start)s, the first day that the tracker covers "
        "(%(years)s). They still count in the totals.",
        count,
        number=formats.number(count),
        start=formats.day_month_year(SCOPE_START),
        years=", ".join(
            formats.join(str(year), formats.number(n)) for year, n in years.items()
        ),
    )


def coarse_date_note(incidents: pd.DataFrame, weekly: bool) -> str:
    """Say how many incidents the bars leave out for a date too coarse for them.

    Args:
        incidents: One row for each such incident, with `line_date` and `line_precision`.
        weekly: True for weekly bins, False for monthly bins.
    """
    if incidents.empty:
        return ""
    precisions = frozenset(incidents["line_precision"])
    years = incidents["line_date"].dt.year.value_counts().sort_index()
    per_year = ", ".join(
        formats.join(str(year), formats.number(n)) for year, n in years.items()
    )
    count = len(incidents)
    if precisions == {"year"} and weekly:
        return ngettext(
            "%(number)s incident of this selection is left out of the bars, "
            "because the date is known to the year only and the bars are weekly "
            "(%(years)s). They still count in the totals.",
            "%(number)s incidents of this selection are left out of the bars, "
            "because the date is known to the year only and the bars are weekly "
            "(%(years)s). They still count in the totals.",
            count,
            number=formats.number(count),
            years=per_year,
        )
    if precisions == {"year"}:
        return ngettext(
            "%(number)s incident of this selection is left out of the bars, "
            "because the date is known to the year only and the bars are monthly "
            "(%(years)s). They still count in the totals.",
            "%(number)s incidents of this selection are left out of the bars, "
            "because the date is known to the year only and the bars are monthly "
            "(%(years)s). They still count in the totals.",
            count,
            number=formats.number(count),
            years=per_year,
        )
    if precisions == {"month"} and weekly:
        return ngettext(
            "%(number)s incident of this selection is left out of the bars, "
            "because the date is known to the month only and the bars are weekly "
            "(%(years)s). They still count in the totals.",
            "%(number)s incidents of this selection are left out of the bars, "
            "because the date is known to the month only and the bars are weekly "
            "(%(years)s). They still count in the totals.",
            count,
            number=formats.number(count),
            years=per_year,
        )
    if precisions == {"month"}:
        return ngettext(
            "%(number)s incident of this selection is left out of the bars, "
            "because the date is known to the month only and the bars are monthly "
            "(%(years)s). They still count in the totals.",
            "%(number)s incidents of this selection are left out of the bars, "
            "because the date is known to the month only and the bars are monthly "
            "(%(years)s). They still count in the totals.",
            count,
            number=formats.number(count),
            years=per_year,
        )
    if weekly:
        return ngettext(
            "%(number)s incident of this selection is left out of the bars, "
            "because the date is known to the month or the year only and the bars "
            "are weekly (%(years)s). They still count in the totals.",
            "%(number)s incidents of this selection are left out of the bars, "
            "because the date is known to the month or the year only and the bars "
            "are weekly (%(years)s). They still count in the totals.",
            count,
            number=formats.number(count),
            years=per_year,
        )
    return ngettext(
        "%(number)s incident of this selection is left out of the bars, "
        "because the date is known to the month or the year only and the bars "
        "are monthly (%(years)s). They still count in the totals.",
        "%(number)s incidents of this selection are left out of the bars, "
        "because the date is known to the month or the year only and the bars "
        "are monthly (%(years)s). They still count in the totals.",
        count,
        number=formats.number(count),
        years=per_year,
    )


def incidents_help() -> str:
    """Give the help of the figure Incidents, also the help of the tile "All incidents"."""
    return gettext(
        "The incidents that pass the filters. An incident that several "
        "sources report counts once."
    )


def approximate_help() -> str:
    """Say what the mark of an approximate date means: the help of each date column and the caption of the map."""
    return gettext(
        "A date shows to the precision that the source gives: the day, the month "
        "or the year. A day followed by %(mark)s is a day that the source marks "
        "as approximate.",
        mark=APPROXIMATE_MARK,
    )


def latest_heading() -> str:
    """The heading of the block of the latest incidents, on the Overview and on the static front page."""
    return gettext("Latest incidents")


def latest_caption(count: int, rough_dates: bool = True) -> str:
    """The caption under the latest incidents: their order and the dates known to the month or the year.

    Args:
        count: The number of incidents listed.
        rough_dates: True when a listed date is known to the month or the year.
            The second sentence explains these dates, so the caption has it only
            then. The dashboard always has it.
    """
    if not rough_dates:
        return ngettext(
            "The incident with the newest date.",
            "The %(count)d incidents with the newest dates, newest first, one "
            "line for each incident.",
            count,
        )
    return ngettext(
        "The incident with the newest date. An incident with a date known to the "
        "month or year only shows the month or the year, and stands at the 1st "
        "of the month or 1 January in the order.",
        "The %(count)d incidents with the newest dates, newest first, one line "
        "for each incident. An incident with a date known to the month or year "
        "only shows the month or the year, and stands at the 1st of the "
        "month or 1 January in the order.",
        count,
    )


def where_label(code: WherePart, at_sea: bool) -> str:
    """Give the label of one part of the split: its tile, its link and its filter choice.

    The words are the ones of the split line, or a shorter form of them in French.
    A tile opens the Incidents page on its part, so the filter of that page names
    the part with the same words as the tile.

    Args:
        code: The code of the part, from `WHERE_PARTS`.
        at_sea: True when every incident with no country is at sea, as
            `WhereSplit.at_sea` says.

    Returns:
        "At a place" for `located`, "In a country only" for `country`, and for
        `none` "At sea only" when `at_sea`, else "With no country".
    """
    if code == "located":
        return gettext("At a place")
    if code == "country":
        return gettext("In a country only")
    return gettext("At sea only") if at_sea else gettext("With no country")


def place_help(code: PlaceCode, at_sea: bool) -> str:
    """Give the help of one place tile, the same on every page that draws it.

    The words come from the texts that define each part: a point on the map
    (`views.has_point`), a country with no point, and no point and no country.

    Args:
        code: The code of the part.
        at_sea: True when every incident with no country is at sea, as
            `WhereSplit.at_sea` says.

    Returns:
        The help text of the tile.
    """
    if code == "all":
        return incidents_help()
    if code == "none":
        return (
            gettext(
                "The incidents with no point on the map whose source names only "
                "a sea and no country."
            )
            if at_sea
            else gettext("The incidents with no point on the map and no country.")
        )
    return {
        "located": gettext(
            "The incidents with a point on the map: coordinates from the "
            "source, or the town centre (GeoNames) of the place that the "
            "source names."
        ),
        "country": gettext("The incidents with a country and no point on the map."),
    }[code]


def timeline_title(weekly: bool) -> str:
    """The title of a timeline of incidents, by the size of its bins."""
    return gettext("Incidents per week") if weekly else gettext("Incidents per month")


def timeline_alt(weekly: bool, group: str | None = None) -> str:
    """The accessible name of a timeline: what it shows, and for which group.

    Args:
        weekly: True for weekly bins, False for monthly bins.
        group: The group that the chart is about, when a page draws one chart
            for each group, or None.
    """
    name = (
        gettext("Bar chart of the incidents per week, by domain")
        if weekly
        else gettext("Bar chart of the incidents per month, by domain")
    )
    return name if group is None else formats.join(name, group)


def domain_mix_alt(group: str | None = None) -> str:
    """The accessible name of the bars of the domains: what they show, and for which group.

    Args:
        group: The group that the chart is about, or None.
    """
    name = gettext("Bar chart of the incidents per domain")
    return name if group is None else formats.join(name, group)


def points_map_alt(with_layer: bool = False) -> str:
    """The accessible name of the map of the incidents at a place.

    Args:
        with_layer: True when the map also draws the GNSS interference layer.
    """
    if with_layer:
        return gettext(
            "Map of the incidents at a place, coloured by domain, "
            "with GNSS interference"
        )
    return gettext("Map of the incidents at a place, coloured by domain")


def timeline_table_alt(weekly: bool, group: str | None = None) -> str:
    """The accessible name of the table of a timeline: what it shows, and for which group.

    Args:
        weekly: True for weekly bins, False for monthly bins.
        group: The group that the table is about, or None.
    """
    name = (
        gettext("Incidents per week, by domain")
        if weekly
        else gettext("Incidents per month, by domain")
    )
    return name if group is None else formats.join(name, group)


def domain_table_alt(group: str | None = None) -> str:
    """The accessible name of the table of the domain bars.

    Args:
        group: The group that the table is about, or None.
    """
    name = gettext("Incidents per domain")
    return name if group is None else formats.join(name, group)


def country_table_alt(group: str | None = None) -> str:
    """The accessible name of the table of the country bars.

    Args:
        group: The group that the table is about, or None.
    """
    name = gettext("Incidents per country affected, by domain")
    return name if group is None else formats.join(name, group)


def timeline_table_label(weekly: bool) -> str:
    """The label of the expander that holds the table of a timeline."""
    return (
        gettext("Incidents per week, as a table")
        if weekly
        else gettext("Incidents per month, as a table")
    )


def domain_table_label() -> str:
    """The label of the expander that holds the table of the domain bars."""
    return gettext("Incidents per domain, as a table")


def empty_cell_note() -> str:
    """The note of a table whose empty cell means that no incident is counted."""
    return gettext("An empty cell means no incident.")


def sideways_note() -> str:
    """The note of a table with a column for each domain, which a phone cannot show whole.

    It starts with its condition, because the dashboard cannot read the width of
    the screen and shows the note at each width.
    """
    return gettext(
        "When the table is wider than the page, scroll it sideways to see every domain."
    )


def timeline_table_note(weekly: bool) -> str:
    """The note of the table of a timeline: its empty cells and its missing bins.

    Args:
        weekly: True for weekly bins, False for monthly bins.
    """
    missing = (
        gettext("A week with no incident has no row.")
        if weekly
        else gettext("A month with no incident has no row.")
    )
    return f"{empty_cell_note()} {missing}"


def tables_switch_label(group: str) -> str:
    """The label of the switch that shows the tables of the charts of one group.

    Args:
        group: The group of the charts, so that no two switches of a page share a name.
    """
    return formats.join(gettext("Show the tables of the charts"), group)


def tile_helps(
    countries_help: str,
    delayed_names: Sequence[str],
    official: Mapping[str, int],
    official_count: int = 0,
    total: int = 0,
) -> dict[str, str]:
    """Build the help text of each headline figure.

    The help of a tile is only in its help icon: no block repeats it.

    Args:
        countries_help: The help text of the Countries tile.
        delayed_names: The short names of the selected sources that publish with
            a delay or have stopped.
        official: The count of official attributions by state code, named here
            in the page language.
        official_count: The incidents with an `official` row.
        total: The incidents of the selection.

    Returns:
        The help text by tile. The keys are the English tile labels, used as
        codes: the page looks a text up by its key and translates the label
        where it shows it.
    """
    if delayed_names:
        last_30 = gettext(
            "Compared with the 30 days before. Ignores the period filter. "
            "Leaves out %(names)s: a source that publishes with a delay or has "
            "stopped always has fewer events in the last 30 days.",
            names=", ".join(delayed_names),
        )
    else:
        last_30 = gettext(
            "Compared with the 30 days before. Ignores the period filter."
        )
    if official:
        attributed = gettext(
            "%(count)s of %(total)s incidents have an official attribution: a "
            "public authority attributed them to a state, by state: %(states)s. "
            "An attribution is a statement of its author, not a fact.",
            count=formats.number(official_count),
            total=formats.number(total),
            states=", ".join(
                f"{country_name(code)} {formats.number(n)}"
                for code, n in official.items()
            ),
        )
    else:
        attributed = gettext(
            "No incident of this selection has an official attribution. "
            "An attribution is a statement of its author, not a fact."
        )
    return {
        "Incidents": incidents_help(),
        "Last 30 days": last_30,
        "Countries": countries_help,
        "Officially attributed": attributed,
    }


def split_line(split: WhereSplit, *, with_bars: bool = True) -> str:
    """The line that says where each listed incident is shown.

    A part with no incident has no pointer.

    Args:
        split: The counts from `where_split`.
        with_bars: True when the bars show the incidents of a country only, False
            when nothing shows them.
    """
    located = (
        gettext("%(count)s at a place (map)", count=formats.number(split.located))
        if split.located
        else gettext("%(count)s at a place", count=formats.number(split.located))
    )
    if not split.countries_only:
        countries = gettext("%(count)s in a country only", count="0")
    elif with_bars:
        countries = gettext(
            "%(count)s in a country only (bars)",
            count=formats.number(split.countries_only),
        )
    else:
        countries = gettext(
            "%(count)s in a country only", count=formats.number(split.countries_only)
        )
    no_country = formats.number(split.no_country)
    if not split.no_country:
        last = (
            gettext("%(count)s at sea only", count="0")
            if split.at_sea
            else gettext("%(count)s with no country", count="0")
        )
    elif split.at_sea:
        last = gettext("%(count)s at sea only", count=no_country)
    else:
        last = gettext("%(count)s with no country", count=no_country)
    return ngettext(
        "%(total)s incident: %(located)s, %(countries)s, %(last)s",
        "%(total)s incidents: %(located)s, %(countries)s, %(last)s",
        split.total,
        total=formats.number(split.total),
        located=located,
        countries=countries,
        last=last,
    )


@dataclass(frozen=True)
class ChartNotes:
    """The text of a chart split in a warning and details.

    `visible` is the warning, shown as body text (empty when there is none).
    `blocks` are the details, as pairs of a label and its paragraphs: each pair
    is one block that opens on a tap, closed when the page loads.
    """

    visible: str
    blocks: tuple[tuple[str, tuple[str, ...]], ...]


def timeline_notes(
    stop_texts: Sequence[str],
    left_out: str,
    open_bin_date: str = "",
    data_page: bool = True,
    first_bin_date: str = "",
) -> ChartNotes:
    """Split the note of the timeline in its warning and its blocks.

    Args:
        stop_texts: One paragraph for each source that stops.
        left_out: The note on the incidents that the bars leave out, or an empty
            string.
        open_bin_date: The date of the data, when the chart has a lighter last
            bar, else an empty string.
        data_page: Whether the warning points to the Sources table of the Data
            and method page. False for a front end that has no such page.
        first_bin_date: The first covered day, when the chart has a lighter
            first bar that holds only part of its week or month, else an empty
            string.

    Returns:
        The warning, then "How to read the counts", then "Where each source
        stops" when at least one source stops.
    """
    if data_page:
        visible = gettext(
            "Counts follow source coverage, not only reality: each source covers "
            "its own period (see the Sources table on the Data and method page)."
        )
    else:
        visible = gettext(
            "Counts follow source coverage, not only reality: each source covers "
            "its own period."
        )
    if stop_texts:
        visible += " " + gettext(
            "A lower bar after a source stops does not mean fewer incidents."
        )
    reading = [
        gettext(
            "An incident counts in each domain that one of its sources gives it, "
            "so the counts by domain can add up to more than the number of "
            "incidents."
        )
    ]
    if first_bin_date:
        reading.append(
            gettext(
                "The lighter first bar counts the incidents from %(date)s, the "
                "first day of the period or of the data.",
                date=first_bin_date,
            )
        )
    if open_bin_date:
        reading.append(
            gettext(
                "The lighter last bar counts the incidents up to %(date)s, the "
                "date of the data: its period is not over.",
                date=open_bin_date,
            )
        )
    if left_out:
        reading.append(left_out)
    blocks = [(gettext("How to read the counts"), tuple(reading))]
    if stop_texts:
        blocks.append((gettext("Where each source stops"), tuple(stop_texts)))
    return ChartNotes(visible, tuple(blocks))


def coordinate_sources(
    names_with: Sequence[str], names_without: Sequence[str]
) -> tuple[str, ...]:
    """The paragraphs that name the sources with and without coordinates.

    Args:
        names_with: The shown names of the sources with coordinates.
        names_without: The shown names of the sources with no coordinates.
    """
    paragraphs = [
        gettext("Sources with coordinates: %(names)s.", names=", ".join(names_with))
    ]
    if names_without:
        paragraphs.append(
            gettext(
                "Sources with no coordinates: %(names)s.",
                names=", ".join(names_without),
            )
        )
    return tuple(paragraphs)


def map_notes(
    names_with: Sequence[str], names_without: Sequence[str], data_page: bool = True
) -> ChartNotes:
    """Split the note of the points map in its two blocks, with no warning.

    Args:
        names_with: The shown names of the sources with coordinates.
        names_without: The shown names of the sources with no coordinates.
        data_page: True for the dashboard, which has a list under the map and a
            Domain filter. False for the front page, which has neither, so its
            texts do not name them.

    Returns:
        The blocks "Markers and legend" and "Sources with and without
        coordinates".
    """
    if data_page:
        group = gettext(
            "Each incident is one point. The map groups the close points of one "
            "colour into a disc with their number, and a group splits when you "
            "zoom in. A group has no hover: zoom in until it splits, or choose "
            "the place in the list under the map. Zoomed in, a place with "
            "several incidents shows no number, and hovering over it gives the "
            "count."
        )
        legend = gettext(
            "The legend lists only the colours on the map: the domain of each "
            'place of one domain, and "Several domains". It is not the Domain '
            "filter."
        )
    else:
        group = gettext(
            "Each incident is one point. The map groups the close points of one "
            "colour into a disc with their number, and a group splits when you "
            "zoom in. A group has no hover: zoom in until it splits. Zoomed in, "
            "a place with several incidents shows no number, and hovering over "
            "it gives the count."
        )
        legend = gettext(
            "The legend lists only the colours on the map: the domain of each "
            'place of one domain, and "Several domains".'
        )
    markers = [
        group,
        gettext(
            "A place whose incidents are all in one domain has the colour of "
            'that domain. A place with several domains has the colour "Several '
            'domains"; an incident in two domains counts in both.'
        ),
        legend,
    ]
    sources = coordinate_sources(names_with, names_without)
    return ChartNotes(
        "",
        (
            (gettext("Markers and legend"), tuple(markers)),
            (str(COORDINATE_SOURCES_HEADING), sources),
        ),
    )


def map_count_line(located: int, total: int, names: Sequence[str]) -> str:
    """Say how many incidents have a point on the map, and from which sources.

    Args:
        located: The incidents that the map draws.
        total: The incidents of the selection, the value of the figure
            "Incidents".
        names: The short names of the sources with coordinates.
    """
    return ngettext(
        "%(located)s of %(total)s incident has a point on the map, all from %(names)s.",
        "%(located)s of %(total)s incidents have a point on the map, all from "
        "%(names)s.",
        total,
        located=formats.number(located),
        total=formats.number(total),
        names=", ".join(names),
    )


def count_title(count: int, where: Literal["located", "country"]) -> str:
    """Build the heading of a chart: the count, "incident(s)", then where.

    Args:
        count: The number of incidents that the chart shows.
        where: `located` for the incidents at a place, `country` for those
            in a country with no point on the map.
    """
    if where == "located":
        return ngettext(
            "%(number)s incident at a place",
            "%(number)s incidents at a place",
            count,
            number=formats.number(count),
        )
    return ngettext(
        "%(number)s incident in a country only (no point on the map)",
        "%(number)s incidents in a country only (no point on the map)",
        count,
        number=formats.number(count),
    )


def selection_size(count: int) -> str:
    """Build the sentence for the size of a selection of incidents.

    Args:
        count: The number of incidents in the selection.
    """
    return ngettext(
        "%(number)s incident in the selection.",
        "%(number)s incidents in the selection.",
        count,
        number=formats.number(count),
    )


def filter_line(unfiltered: bool, shown: int, total: int) -> str:
    """Build the line that tells whether a filter is on.

    Args:
        unfiltered: True when no filter is on.
        shown: The number of incidents that the page counts with the filters.
        total: The number of incidents that the page counts with no filter.
    """
    if unfiltered:
        return gettext("No filter: all incidents")
    return gettext(
        "Filters on: %(shown)s of %(total)s incidents",
        shown=formats.number(shown),
        total=formats.number(total),
    )


def data_line(date: str) -> str:
    """Build the line that gives the date of the data.

    Args:
        date: The date of the data revision, `YYYY-MM-DD` in UTC.
    """
    return gettext("Data of %(date)s", date=date)


def state_incidents_label(state: str, count: int) -> str:
    """Build the label of the expander of a state: its name and its count.

    Args:
        state: The name of the state.
        count: The number of incidents that the sources link to it.
    """
    return ngettext(
        "%(state)s: %(number)s incident",
        "%(state)s: %(number)s incidents",
        count,
        state=state,
        number=formats.number(count),
    )


def no_state_named_label(count: int) -> str:
    """Build the label of the expander "No state named", with its count.

    Args:
        count: The number of incidents that name no state.
    """
    return ngettext(
        "No state named: %(number)s incident",
        "No state named: %(number)s incidents",
        count,
        number=formats.number(count),
    )


def level_incidents(count: int) -> str:
    """Build the caption of a level in an expander: the count of incidents.

    Args:
        count: The number of incidents at the level.
    """
    return ngettext(
        "%(number)s incident",
        "%(number)s incidents",
        count,
        number=formats.number(count),
    )


def footer_text(
    *,
    repo_id: str,
    revision: str,
    revision_date: str | None,
    configured: str,
    hub_failure: str | None,
    unreachable: str,
    from_snapshot: bool,
) -> tuple[str, bool]:
    """Build the footer: the revision of the data, or why it may be out of date.

    Args:
        repo_id: The Hub dataset that the data comes from.
        revision: The revision of the data that the page shows.
        revision_date: The date of that revision, or None.
        configured: The revision that the app is set to read.
        hub_failure: Why the Hub was not used, or None when it was.
        unreachable: The value of `hub_failure` when the Hub gave no answer.
        from_snapshot: True when the page shows the bundled snapshot, False when
            it shows the data of a read of the Hub (also the last good read that
            a failed read left in place). The notice names the snapshot only in
            the first case.

    Returns:
        The text, and whether it is a failure notice (shown as a paragraph)
        rather than a plain caption.
    """
    if revision_date:
        revision_note = gettext(
            "revision %(revision)s of %(date)s",
            revision=revision[:7],
            date=revision_date,
        )
    else:
        revision_note = gettext("revision %(revision)s", revision=revision[:7])
    if not hub_failure:
        return (
            gettext(
                "Data: %(repo)s on Hugging Face, %(note)s.",
                repo=repo_id,
                note=revision_note,
            ),
            False,
        )
    if hub_failure == unreachable:
        if from_snapshot:
            text = gettext(
                "The Hub could not be reached: showing the snapshot bundled with "
                "the app (%(note)s). The data may be older than the published "
                "tables.",
                note=revision_note,
            )
        else:
            text = gettext(
                "The Hub could not be reached: showing the data of the last "
                "successful read (%(note)s). The data may be older than the "
                "published tables.",
                note=revision_note,
            )
        return text, True
    if from_snapshot:
        text = gettext(
            "The data could not be read at revision %(configured)s: showing the "
            "snapshot bundled with the app (%(note)s). The data may be older than "
            "the published tables.",
            configured=configured,
            note=revision_note,
        )
    else:
        text = gettext(
            "The data could not be read at revision %(configured)s: showing the "
            "data of the last successful read (%(note)s). The data may be older "
            "than the published tables.",
            configured=configured,
            note=revision_note,
        )
    return text, True


def footer_line(note: str, refresh: str | None, version: str) -> str:
    """Build the data line of the footer.

    Args:
        note: The revision of the data, or the notice of a failed read, from
            `footer_text`.
        refresh: The refresh line, or None on the Overview, which shows it under
            its figures.
        version: The version of the app.
    """
    parts = [note]
    if refresh:
        parts.append(refresh)
    parts.append(gettext("Version %(version)s.", version=version))
    parts.append(str(LICENCE_LINE))
    return " ".join(parts)


def stop_texts(stops: Sequence[SourceStop]) -> list[str]:
    """Return the text of each source that stops its data before the period."""
    return [stop_text(stop, SHOWN_NAMES[stop.source]) for stop in stops]


def domain_note_text(note: DomainNote) -> str:
    """Say where cyber comes from and which domains no source records after a date.

    The facts come from `domain_note`. Each fact is written only when it has
    content, and the note gives the end of a source at its precision, as the stop
    note of the timeline does.

    Args:
        note: The facts of the sentence by the domain chart.

    Returns:
        The sentences, joined by a space.
    """
    parts = []
    if note.cyber:
        count, names = len(note.cyber), ", ".join(SOURCE_NAMES[n] for n in note.cyber)
        if note.cyber_only == note.cyber:
            parts.append(
                ngettext(
                    "Cyber comes from %(names)s, which records only cyber.",
                    "Cyber comes from %(names)s, which record only cyber.",
                    count,
                    names=names,
                )
            )
        else:
            parts.append(gettext("Cyber comes from %(names)s.", names=names))
            if note.cyber_only:
                parts.append(
                    ngettext(
                        "%(names)s records only cyber.",
                        "%(names)s record only cyber.",
                        len(note.cyber_only),
                        names=", ".join(SOURCE_NAMES[n] for n in note.cyber_only),
                    )
                )
    labels = translated(DOMAIN_LABELS)
    for end in note.ends:
        parts.append(
            ngettext(
                "After %(when)s, no source records this domain: %(domains)s.",
                "After %(when)s, no source records these domains: %(domains)s.",
                len(end.domains),
                when=covers_text(end.last_day, end.covers),
                domains=", ".join(labels[d] for d in end.domains),
            )
        )
    return " ".join(parts)


def no_coordinates_note(names: Sequence[str]) -> str:
    """Say that none of the selected incidents has coordinates, and which sources give none.

    The Where section of the dashboard and the static front page both show this
    text where the map would be.

    Args:
        names: The shown names of the sources with no coordinates.
    """
    return gettext(
        "None of the selected incidents has coordinates. Sources with no "
        "coordinates: %(names)s.",
        names=", ".join(names),
    )


def shown_timeline_notes(
    shown: Shown,
    stops: Sequence[SourceStop],
    weekly: bool,
    data_date: str,
    data_page: bool = True,
) -> ChartNotes:
    """The notes of the timeline of a filter state, for each front end.

    The dashboard and the static front page both draw the notes of the timeline
    from here, so they say the same about the lighter first and last bars, the incidents
    that the bars leave out and the sources that stop.

    Args:
        shown: The tables of the filter state.
        stops: The sources that stop before the end of the period.
        weekly: Whether the bars count weeks.
        data_date: The date of the data, as the chart gets it.
        data_page: Whether the warning points to the Data and method page, as
            `timeline_notes` takes it.
    """
    return timeline_notes(
        stop_texts(stops),
        left_out_note(shown.left_out, weekly),
        open_bin_date(shown.timeline["line_date"], data_date, weekly),
        data_page,
        partial_first_bin_date(shown.timeline["line_date"], shown.first_day, weekly),
    )


def figure_values(shown: Shown) -> dict[str, str]:
    """The written value of each headline figure of the tables.

    The dashboard and the static front page both show these four values, so they
    show the same numbers.

    Args:
        shown: The tables of the filter state.

    Returns:
        The value by the code of the figure, the key of `TILE_LABELS`.
    """
    return {
        "Incidents": formats.number(len(shown.lines)),
        "Last 30 days": formats.number(int(shown.last_30)),
        "Countries": formats.number(len(shown.by_country)),
        "Officially attributed": formats.share(shown.official_count / len(shown.lines)),
    }


def last_30_sources(
    no_delay_sources: Sequence[str], delayed_names: Sequence[str]
) -> str:
    """Name the sources that the figure "Last 30 days" counts, when it leaves one out.

    The figure counts only the selected sources that publish with no delay, while
    the other figures count all the selected sources. The dashboard and the
    static front page both show this line, so they say the same.

    Args:
        no_delay_sources: The codes of the sources that the figure counts,
            `Shown.no_delay_sources`.
        delayed_names: The short names of the selected sources that the figure
            leaves out, `Shown.delayed_names`.

    Returns:
        The line, or an empty string when the figure leaves out no source.
    """
    if not delayed_names:
        return ""
    if not no_delay_sources:
        return gettext(
            "No selected source is counted: each one publishes with a delay or "
            "has stopped."
        )
    return gettext(
        "%(names)s only",
        names=", ".join(SOURCE_NAMES[name] for name in no_delay_sources),
    )


def last_30_change(shown: Shown) -> str:
    """The written change of the last 30 days against the 30 days before."""
    return formats.number(int(shown.last_30 - shown.previous_30))


def covers_text(last: pd.Timestamp, covers: str) -> str:
    """The last covered day, worded at what its date covers: a day, a month or a year."""
    return {
        "day": formats.day_month_year(last),
        "month": formats.month_year(last),
        "year": str(last.year),
    }[covers]


def stop_text(stop: SourceStop, name: str) -> str:
    """Say where a frozen source stops, why, and what the bars do after that."""
    when = covers_text(stop.last_day, stop.covers)
    return gettext(
        "%(name)s covers events up to %(when)s. %(reason)s After that date the "
        "bars leave out this source, so a lower bar after it does not mean fewer "
        "incidents.",
        name=name,
        when=when,
        reason=gettext(stop.reason),
    )


def outside_note(
    outside: pd.DataFrame, selected: Collection[str], on_list_empty: bool
) -> str:
    """The sentence that names the states outside the list that incidents name.

    Args:
        outside: The memberships of the states outside the list.
        selected: The codes of the Countries filter.
        on_list_empty: True when no state of the list is counted.

    Returns:
        The sentence, or "" when the incidents name no such state.
    """
    counts = sort_by_name(
        count_by_country(outside), ["events", "country"], ascending=[False, True]
    )
    if counts.empty:
        return ""
    named = ", ".join(
        f"{name} ({formats.number(n)})"
        for name, n in zip(counts["country"], counts["events"])
    )
    if selected and on_list_empty:
        return gettext(
            "The Countries filter selects states outside the list, not counted "
            "here: %(states)s.",
            states=named,
        )
    return gettext(
        "The incidents also name states outside the list, not counted here: "
        "%(states)s.",
        states=named,
    )


def no_country_named() -> str:
    """The line that says that no incident of the selection names a country."""
    return gettext("No country named.")


def no_country_note(outside: pd.DataFrame, selected: Collection[str]) -> str:
    """The line that stands for a table of countries with no row.

    When the incidents name only states outside the list, the sentence on these
    states says so, because "No country named." would be untrue.

    Args:
        outside: The memberships of the states outside the list, from `Shown`.
        selected: The codes of the Countries filter.

    Returns:
        The `outside_note` sentence when there is one, else `no_country_named`.
    """
    return outside_note(outside, selected, True) or no_country_named()


def country_only_caption(
    total: int, bars: CountryOnly, selected: Collection[str], limit: int | None = None
) -> str:
    """The caption of the bars: its limit, then the sentences that apply.

    Args:
        total: The incidents with a country and no point.
        bars: The counts from `country_only`.
        selected: The codes of the Countries filter.
        limit: The number of countries that the chart draws, None for all.
    """
    sentences = [
        gettext(
            "Incidents with a country and no point on the map, states of the "
            "European list only. An incident counts once in each country, in each "
            "domain that its sources give it for that country."
        )
    ]
    added = int(country_bars(bars.counts, limit)["count"].sum())
    if added > total:
        sentences.append(
            gettext(
                "The bars add up to %(added)s, more than the %(total)s incidents.",
                added=formats.number(added),
                total=formats.number(total),
            )
        )
    if bars.several:
        sentences.append(
            gettext(
                "%(several)s of these %(total)s incidents name several countries: "
                "their parts are hatched.",
                several=formats.number(bars.several),
                total=formats.number(total),
            )
        )
    if not bars.counts.empty:
        sentences.append(
            gettext(
                "The bars use a linear scale, so small parts can be too thin to "
                "see: the table under the chart gives every count. The number at "
                "the end of a bar counts all domains and keeps that count when a "
                "domain is hidden. A click on a domain in the legend hides its "
                "bars; a double-click shows it alone, with the scale fitted to it."
            )
        )
        sentences.append(
            gettext(
                "The bars count only the incidents with no point on the map. The "
                "table gives, next to them, all the incidents of each country, as "
                "the countries map counts them."
            )
        )
    note = outside_note(bars.outside, selected, bars.counts.empty)
    return f"{' '.join(sentences)} {note}".strip()


def month_note(lines: pd.DataFrame, days: int | None, names: Mapping[str, str]) -> str:
    """Say which sources give some dates to the month or year only.

    Args:
        lines: The lines of `incident_lines` of the selected sources, before the
            period filter.
        days: Length of the period filter in days, None for all time.
        names: The shown name of each source, in the order of the registry.

    Returns:
        The note, or "" for all time or when no line has a `month` or `year`
        date precision.
    """
    if days is None:
        return ""
    named = set(
        lines.loc[lines["date_precision"].isin(COARSE_PRECISIONS), "line_source"]
    )
    if not named:
        return ""
    listed = ", ".join(shown for name, shown in names.items() if name in named)
    return gettext(
        "Some dates are known to the month or year only (%(names)s): the event "
        "is dated the 1st of the month the source gives, or 1 January when it "
        "gives the year only. Such an event counts in a period only if that "
        "date falls inside it, so an event of the month that contains the "
        "period start can be left out.",
        names=listed,
    )


def last_30_note() -> str:
    """The caption of the "last 30 days" figure when it counts a month or year date."""
    return gettext(
        "An event with a date known to the month or year only is dated the 1st of "
        "the month or 1 January, and counts in a window only if that date falls "
        "inside it."
    )


def covered_sources(names: Sequence[str]) -> str:
    """The short name of each source with what it covers, in brackets, as "EODI (drones), Leiden (Russian operations)".

    Args:
        names: The keys of the sources, in the order to show.
    """
    return ", ".join(
        f"{SOURCE_NAMES[name]} ({gettext(SOURCES[name].covers)})" for name in names
    )


def refresh_of(quality: pd.DataFrame | None, sources: int, names: str = "") -> str:
    """The line on when the data was last refreshed and from how many sources.

    Args:
        quality: The quality table of the data, or None when it could not be
            read. It tells a missing table from a table that holds no fetch time.
        sources: The number of sources that have rows in the data.
        names: The sources with what they cover, from `covered_sources`. The
            front page gives them, and the line then ends with them. The
            dashboard gives none.
    """
    fetched = last_fetch(quality)
    has_table = quality is not None
    if names:
        return refresh_with_names(fetched, has_table, sources, names)
    if not fetched and has_table:
        return ngettext(
            "Refresh time unknown. Data from %(sources)d source.",
            "Refresh time unknown. Data from %(sources)d sources.",
            sources,
            sources=sources,
        )
    if not fetched:
        return ngettext(
            "Refresh time unknown (no quality table). Data from %(sources)d source.",
            "Refresh time unknown (no quality table). Data from %(sources)d sources.",
            sources,
            sources=sources,
        )
    return ngettext(
        "Last refreshed %(time)s. Data from %(sources)d source.",
        "Last refreshed %(time)s. Data from %(sources)d sources.",
        sources,
        time=fetched,
        sources=sources,
    )


def refresh_with_names(fetched: str, has_table: bool, sources: int, names: str) -> str:
    """The refresh line of `refresh_of` with the names of the sources after the count.

    Args:
        fetched: The time of the last fetch, or an empty text.
        has_table: True when the quality table could be read.
        sources: The number of sources that have rows in the data.
        names: The sources with what they cover.
    """
    if not fetched and has_table:
        return ngettext(
            "Refresh time unknown. Data from %(sources)d source: %(names)s.",
            "Refresh time unknown. Data from %(sources)d sources: %(names)s.",
            sources,
            sources=sources,
            names=names,
        )
    if not fetched:
        return ngettext(
            "Refresh time unknown (no quality table). Data from %(sources)d source: %(names)s.",
            "Refresh time unknown (no quality table). Data from %(sources)d sources: %(names)s.",
            sources,
            sources=sources,
            names=names,
        )
    return ngettext(
        "Last refreshed %(time)s. Data from %(sources)d source: %(names)s.",
        "Last refreshed %(time)s. Data from %(sources)d sources: %(names)s.",
        sources,
        time=fetched,
        sources=sources,
        names=names,
    )
