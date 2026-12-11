"""Texts of the dashboard that the page shows beside its tables and charts.

The builders here return the notes, the help texts and the lines that say where
each incident is shown, from the counts that `tracker.display.views` computes. They
read `incident_noun` and `WhereSplit` from that module, which imports nothing
from this one. This module has no Streamlit code.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

import pandas as pd

from tracker.display.views import (
    CountryOnly,
    SourceStop,
    WhereSplit,
    count_by_country,
    incident_noun,
)

COUNTRIES_HELP = (
    "States of the European list of the data scope (43 states) that the "
    "selected incidents name."
)


def left_out_note(left_out: pd.DataFrame, weekly: bool) -> str:
    """Say how many incidents the bars leave out, and why. Empty when none.

    Args:
        left_out: The left-out memberships, from `split_timeline`.
        weekly: True for weekly bins, False for monthly bins.
    """
    incidents = left_out.drop_duplicates("cluster_id")
    if incidents.empty:
        return ""
    precisions = set(incidents["line_precision"])
    known = {
        frozenset({"year"}): "the year only",
        frozenset({"month"}): "the month only",
    }.get(frozenset(precisions), "the month or the year only")
    years = incidents["line_date"].dt.year.value_counts().sort_index()
    per_year = ", ".join(f"{year}: {count}" for year, count in years.items())
    count = len(incidents)
    return (
        f"{count} {incident_noun(count)} of this selection "
        f"{'are' if count > 1 else 'is'} left out of the bars, because the date "
        f"is known to {known} and the bars are "
        f"{'weekly' if weekly else 'monthly'} ({per_year}). "
        "They still count in the totals."
    )


def tile_helps(
    countries_help: str,
    delayed_names: Sequence[str],
    official: Mapping[str, int],
) -> dict[str, str]:
    """Build the help text of each summary tile, in tile order.

    One value feeds the help icon of a tile and its entry in the block that
    explains the tiles, so the two cannot differ.

    Args:
        countries_help: The help text of the Countries tile.
        delayed_names: The short names of the selected sources that publish with
            a delay or have stopped.
        official: The count of official attributions by state name.

    Returns:
        The help text by tile label, in the order of the tiles.
    """
    last_30 = "Compared with the 30 days before. Ignores the period filter."
    if delayed_names:
        last_30 += (
            f" Leaves out {', '.join(delayed_names)}: a source that publishes "
            "with a delay or has stopped always has fewer events in the last "
            "30 days."
        )
    if official:
        attributed = "Events a public authority attributed to a state, by state: " + (
            ", ".join(f"{name} {n:,}" for name, n in official.items()) + "."
        )
    else:
        attributed = "No event of this selection has an official attribution."
    return {
        "Incidents": "Events that more than one source reports count once.",
        "Countries": countries_help,
        "Last 30 days": last_30,
        "Officially attributed": (
            attributed + " An attribution is a statement of its author, not a fact."
        ),
    }


def split_line(split: WhereSplit, *, countries_pointer: str | None = "bars") -> str:
    """The line that says where each listed incident is shown.

    A part with no incident has no pointer.

    Args:
        split: The counts from `where_split`.
        countries_pointer: Where the incidents of a country only are shown, or
            None when nothing shows them.
    """

    def part(count: int, text: str, pointer: str | None) -> str:
        if not count:
            return f"0 {text}"
        return f"{count:,} {text} ({pointer})" if pointer else f"{count:,} {text}"

    unit = incident_noun(split.total)
    last = "at sea only" if split.at_sea else "with no country"
    return (
        f"{split.total:,} {unit}: "
        + part(split.located, "at a place", "map")
        + ", "
        + part(split.countries_only, "in a country only", countries_pointer)
        + ", "
        + part(split.no_country, last, "listed below")
    )


def no_country_title(split: WhereSplit) -> str | None:
    """The heading of the block of the incidents with no point and no country.

    Returns:
        The heading, or None when no incident is in that block.
    """
    if not split.no_country:
        return None
    unit = incident_noun(split.no_country)
    kind = "at sea only, no country" if split.at_sea else "with no country"
    return f"{split.no_country:,} {unit} {kind} (no point on the map, no bar)"


def no_country_line(split: WhereSplit, places: Sequence[tuple[str, int]]) -> str:
    """The line that lists the places of the incidents with no country."""
    start = "At sea only, no country" if split.at_sea else "With no country"
    return f"{start}: " + ", ".join(f"{place} ({n:,})" for place, n in places) + "."


@dataclass(frozen=True)
class ChartNotes:
    """The text of a chart split in a warning and details.

    `visible` is the warning, shown as body text (empty when there is none).
    `blocks` are the details, as pairs of a label and its paragraphs: each pair
    is one block that opens on a tap, closed when the page loads.
    """

    visible: str
    blocks: tuple[tuple[str, tuple[str, ...]], ...]


def timeline_notes(stop_texts: Sequence[str], left_out: str) -> ChartNotes:
    """Split the note of the timeline in its warning and its blocks.

    Args:
        stop_texts: One paragraph for each source that stops.
        left_out: The note on the incidents that the bars leave out, or an empty
            string.

    Returns:
        The warning, then "How to read the counts", then "Where each source
        stops" when at least one source stops.
    """
    visible = (
        "Counts follow source coverage, not only reality: each source covers its "
        "own period (see the Sources table)."
    )
    if stop_texts:
        visible += " A lower bar after a source stops does not mean fewer incidents."
    reading = [
        (
            "An incident counts in each domain that one of its sources gives it, "
            "so the counts by domain can add up to more than the number of "
            "incidents."
        )
    ]
    if left_out:
        reading.append(left_out)
    blocks = [("How to read the counts", tuple(reading))]
    if stop_texts:
        blocks.append(("Where each source stops", tuple(stop_texts)))
    return ChartNotes(visible, tuple(blocks))


def map_notes(
    stacked: int, names_with: Sequence[str], names_without: Sequence[str]
) -> ChartNotes:
    """Split the note of the points map in its two blocks, with no warning.

    Args:
        stacked: The count of incidents on the map that share their place with
            other events.
        names_with: The shown names of the sources with coordinates.
        names_without: The shown names of the sources with no coordinates.

    Returns:
        The blocks "Markers and legend" and "Sources with and without
        coordinates".
    """
    markers = []
    if stacked:
        markers.append(
            f"{stacked:,} of the incidents on the map share their place with "
            "other events: hover over a marker to see how many are there. "
            "The Events table lists them all."
        )
    markers += [
        (
            "An event has one marker for each domain that one of its sources "
            "gives it, at the same place."
        ),
        (
            "The legend lists only the domains of the events that have "
            "coordinates: it is not the Domain filter."
        ),
    ]
    sources = [f"Sources with coordinates: {', '.join(names_with)}."]
    if names_without:
        sources.append(f"Sources with no coordinates: {', '.join(names_without)}.")
    return ChartNotes(
        "",
        (
            ("Markers and legend", tuple(markers)),
            ("Sources with and without coordinates", tuple(sources)),
        ),
    )


def count_title(count: int, text: str) -> str:
    """Build the level 4 heading of a chart: the count, "incident(s)", then the text.

    Args:
        count: The number of incidents that the chart shows.
        text: The words that follow the noun.
    """
    return f"#### {count:,} {incident_noun(count)} {text}"


def footer_text(
    *,
    repo_id: str,
    revision: str,
    revision_date: str | None,
    configured: str,
    hub_failure: str | None,
    unreachable: str,
) -> tuple[str, bool]:
    """Build the footer: the revision of the data, or why the snapshot is shown.

    Args:
        repo_id: The Hub dataset that the data comes from.
        revision: The revision of the data that the page shows.
        revision_date: The date of that revision, or None.
        configured: The revision that the app is set to read.
        hub_failure: Why the Hub was not used, or None when it was.
        unreachable: The value of `hub_failure` when the Hub gave no answer.

    Returns:
        The text, and whether it is a failure notice (shown as a paragraph)
        rather than a plain caption.
    """
    revision_note = f"revision {revision[:7]}" + (
        f" of {revision_date}" if revision_date else ""
    )
    if not hub_failure:
        return f"Data: {repo_id} on Hugging Face, {revision_note}.", False
    cause = (
        "The Hub could not be reached"
        if hub_failure == unreachable
        else f"The data could not be read at revision {configured}"
    )
    return (
        f"{cause}: showing the snapshot bundled with the app "
        f"({revision_note}). The data may be older than the published tables."
    ), True


def stop_text(stop: SourceStop, name: str, reason: str) -> str:
    """Say where a frozen source stops, why, and what the bars do after that."""
    last = stop.last_day
    when = {
        "day": f"{last.day} {last:%B %Y}",
        "month": f"{last:%B %Y}",
        "year": f"{last:%Y}",
    }[stop.covers]
    return (
        f"{name} covers events up to {when}. {reason} After "
        "that date the bars leave out this source, so a lower bar after it does "
        "not mean fewer incidents."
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
    counts = count_by_country(outside).sort_values(
        ["events", "country"], ascending=[False, True], kind="stable"
    )
    if counts.empty:
        return ""
    named = ", ".join(
        f"{name} ({n:,})" for name, n in zip(counts["country"], counts["events"])
    )
    start = (
        "The Countries filter selects states outside the list"
        if selected and on_list_empty
        else "The incidents also name states outside the list"
    )
    return f"{start}, not counted here: {named}."


def country_only_caption(
    total: int, bars: CountryOnly, selected: Collection[str]
) -> str:
    """The caption of the bars: its limit, then the sentences that apply.

    Args:
        total: The incidents with a country and no point.
        bars: The counts from `country_only`.
        selected: The codes of the Countries filter.
    """
    text = (
        "Incidents with a country and no point on the map, states of the European "
        "list only. An incident counts once in each country and each domain that "
        "its sources give it."
    )
    added = int((bars.counts["solid"] + bars.counts["hatched"]).sum())
    if added > total:
        text += f" The bars add up to {added:,}, more than the {total:,} incidents."
    if bars.several:
        text += (
            f" {bars.several:,} of these {total:,} incidents name several "
            "countries: their parts are hatched."
        )
    if not bars.counts.empty:
        text += (
            " The bars use a linear scale, so small parts can be too thin to see: "
            "the grid under them gives every count. The first row counts all "
            "domains and keeps that count when a domain is hidden. A click on a "
            "domain in the legend hides its bars and its row; a double-click "
            "shows it alone, with the scale fitted to it."
        )
    note = outside_note(bars.outside, selected, bars.counts.empty)
    return f"{text} {note}".strip()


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
        lines.loc[lines["date_precision"].isin(["month", "year"]), "line_source"]
    )
    if not named:
        return ""
    listed = ", ".join(shown for name, shown in names.items() if name in named)
    return (
        f"Some dates are known to the month or year only ({listed}): the event "
        "is dated the 1st of the month the source gives, or 1 January when it "
        "gives the year only. Such an event counts in a period only if that "
        "date falls inside it, so an event of the month that contains the "
        "period start can be left out."
    )
