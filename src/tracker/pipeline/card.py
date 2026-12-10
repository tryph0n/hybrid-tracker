"""Text of the dataset cards: licences, titles, intro, credits and the sections on the context tables.

`publish.render_card` puts these parts together with the "Versions" section of
`cards/versions-<family>.md`.
"""

from collections.abc import Iterable
from pathlib import Path

from tracker.paths import CARDS_DIR
from tracker.sources import (
    CONTEXT_TABLES,
    REFERENCES,
    SOURCES,
    euvsdisinfo,
    family_sources,
    stanford,
)

LICENCES = {"open": "cc-by-4.0", "nc": "cc-by-nc-4.0"}
"""Licence keyword of the card of each family."""

LICENCE_LINKS = {
    "open": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
    "nc": ("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
}


VERSIONS_HEADING = "## Versions"

TITLES = {
    "open": "Europe Hybrid Incidents",
    "nc": "Europe Hybrid Incidents (NonCommercial)",
}

INTRO = {
    "open": (
        "Drone incidents, sabotage and other events in Europe since 2022, "
        "compiled from open datasets into one event table."
    ),
    "nc": (
        "Drone incidents, sabotage, cyber incidents and other events in Europe "
        "since 2022, compiled from open and NonCommercial datasets into one event "
        "table. It holds every row of the [open dataset]"
        "(https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents) "
        "and the rows of the sources whose licence forbids commercial use."
    ),
}


def versions_path(family: str) -> Path:
    """Path of the file that holds the "Versions" section of one family."""
    return CARDS_DIR / f"versions-{family}.md"


CONTEXT_ROWS = {
    stanford.SOURCE: "one row per cell and day",
    euvsdisinfo.SOURCE: "one row per case",
}
"""What a row of each context table is, for the sentence of the card that lists the tables."""


def credits(family: str, published: Iterable[str] | None = None) -> list[str]:
    """Credit lines of the sources and reference datasets of one family.

    An `open` source or reference is credited in both cards, because the `nc`
    dataset holds its rows too. An `nc` one is credited in the `nc` card only.
    A source is credited only when it is in `published` (default: every source).
    """
    names = family_sources(family, published)
    lines = [
        f"- {SOURCES[name].citation} {SOURCES[name].licence}. <{SOURCES[name].homepage}>"
        for name in names
    ]
    for reference in REFERENCES.values():
        if family == "nc" or reference.family == family:
            lines.append(
                f"- {reference.citation} {reference.licence}. <{reference.homepage}> "
                f"([licence]({reference.licence_url}))"
            )
    return lines


def join_names(names: list[str]) -> str:
    """The names as text: "A", "A and B", "A, B and C"."""
    return ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1]


def tables_sentence(family: str, published: Iterable[str] | None) -> str:
    """The sentence of the card that lists the tables.

    It names the sources that feed `events` and, when the dataset holds a
    context source, the one that feeds its table: a context source has a row in
    `sources` and none in `events`.
    """
    held = family_sources(family, published)
    context = [name for name in held if SOURCES[name].table == "context"]
    events = "the sources listed in `sources`"
    listed = "one row per published source"
    extra = ""
    if context:
        names = [SOURCES[name].short_name for name in held if name not in context]
        events = join_names(names)
        extra = join_names(
            [
                f"`{CONTEXT_TABLES[name]}` (month files, {CONTEXT_ROWS[name]}, "
                f"from {SOURCES[name].short_name}; it has no event)"
                for name in context
            ]
        )
        listed += ", " + join_names([SOURCES[name].short_name for name in held])
        extra += ", "
    return (
        f"Tables: `events` (one row per event, from {events}), {extra}`sources` "
        f"({listed}), `quality` (one row per source and per run, when present) "
        "and, in the open dataset, `threat_actors` (one row per threat group, "
        "with its aliases and country). The data is updated by the pipeline of "
        "the project."
    )


def gnss_section() -> list[str]:
    """The card section on the GNSS interference table."""
    lat, lon = stanford.LAT_RANGE, stanford.LON_RANGE
    return [
        "## GNSS interference",
        "",
        (
            f"The table `{stanford.TABLE}` is a context table, not a list of events. "
            "It has one row per H3 cell (resolution 4) and per day, for the cells "
            f"whose centre is in latitude {lat[0]:.0f} to {lat[1]:.0f} and "
            f"longitude {lon[0]:.0f} to {lon[1]:.0f}. A cell with no aircraft has "
            "no row, so no row means no data, not no interference. The counts are "
            "aircraft-hours, not distinct aircraft. The last 7 days of the table "
            "may still change: the source says that recent results may be "
            "incomplete or temporarily unavailable, and each run fetches these "
            "days again. The columns are in the data dictionary."
        ),
        "",
    ]


def disinformation_section() -> list[str]:
    """The card section on the table of disinformation cases."""
    source = SOURCES[euvsdisinfo.SOURCE]
    start = euvsdisinfo.START_DAY
    return [
        "## Disinformation cases",
        "",
        (
            f"The table `{euvsdisinfo.TABLE}` is a context table, not a list of "
            "events. A row is a case that EUvsDisinfo records as disinformation: "
            "a published claim, not an incident. It has no event row and no "
            "point on the map. The columns are `case_id`, `day`, "
            "`countries_discussed`, `title` and `url`; they are in the data "
            "dictionary."
        ),
        "",
        (
            "- `countries_discussed` holds the countries that the claim is "
            "about, not the place of an attack. A region (for example `EU` or "
            "`Europe`) or a former state (for example `USSR`) gives no country "
            "code, so a case that names only these has an empty cell."
        ),
        (
            "- `title` is the headline of the case as EUvsDisinfo writes it. It "
            "sums up a claim that EUvsDisinfo records as disinformation, and it "
            "is not a statement of fact."
        ),
        (
            f"- The table holds the cases dated from {start.day} {start:%B} "
            f"{start.year}. Each run reads the last {euvsdisinfo.HEAD_DAYS} days "
            "again, and a full read reads every case again every 7 or 8 days, "
            "so the rows may still change."
        ),
        "",
        "Two limits:",
        "",
        (
            "1. A case that EUvsDisinfo removes stays in the table, and a case "
            "dated before the last 30 days that it edits keeps its stored "
            "version, until the next complete full read: every 7 or 8 days, "
            "longer when a full read fails, which the alert shows."
        ),
        (
            "2. When EUvsDisinfo removes a case during a full read, the pages "
            "shift and the full read can miss one other case. That case comes "
            "back at the next complete full read."
        ),
        "",
        (
            f"Credit: {source.citation} Reuse is under the "
            f"[EEAS legal notice]({source.licence_page})."
        ),
        "",
    ]


def context_section(family: str, published: Iterable[str] | None) -> list[str]:
    """The card sections on the context tables, empty when there is none."""
    held = family_sources(family, published)
    lines: list[str] = []
    if stanford.SOURCE in held:
        lines += gnss_section()
    if euvsdisinfo.SOURCE in held:
        lines += disinformation_section()
    return lines
