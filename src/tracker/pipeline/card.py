"""Text of the dataset cards: licences, titles, intro, credits and the sections on the context tables.

`render_card` puts these parts together with the "Versions" section of
`cards/versions-<family>.md`.
"""

from collections.abc import Iterable
from pathlib import Path

from tracker.errors import UserError
from tracker.layout import ACTORS_FILE, EVENTS_FILE, QUALITY_FILE, SOURCES_FILE
from tracker.paths import CARDS_DIR, CURATION_DIR
from tracker.reference import actors
from tracker.sources import (
    ACTORS_FAMILY,
    CONTEXT_TABLES,
    DATASETS,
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
        f"(https://huggingface.co/datasets/{DATASETS['open']}) "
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


def configs(files: set[str]) -> str:
    """The `configs` block of the card, for the Parquet files that are present.

    `events.csv` is not listed: the viewer would show the events twice. A table
    of month files (`<table>/<YYYY>-<MM>.parquet`) is one config, with the
    pattern `<table>/*.parquet`, which covers every month file.
    """
    entries = [("events", EVENTS_FILE), ("sources", SOURCES_FILE)]
    if QUALITY_FILE in files:
        entries.append(("quality", QUALITY_FILE))
    if ACTORS_FILE in files:
        entries.append(("threat_actors", ACTORS_FILE))
    tables = sorted({name.split("/")[0] for name in files if "/" in name})
    entries += [(table, f"{table}/*.parquet") for table in tables]
    lines = ["configs:"]
    for position, (name, path) in enumerate(entries):
        lines.append(f"  - config_name: {name}")
        if position == 0:
            lines.append("    default: true")
        lines.extend(
            ["    data_files:", "      - split: train", f"        path: {path}"]
        )
    return "\n".join(lines)


def curated_countries(lines: list[actors.Curation]) -> list[str]:
    """The "Curated countries" section: one table row per curated country.

    Returns:
        Lines of Markdown, or an empty list when no line has a country.
    """
    rows = [line for line in lines if line.country]
    if not rows:
        return []
    table = [
        "| Group | Country | Reserve (words of the source) | Sources |",
        "| --- | --- | --- | --- |",
    ]
    for line in sorted(rows, key=lambda row: row.actor.casefold()):
        table.append(
            f"| {line.actor} | {line.country} | "
            f'"{line.country_quote}" | '
            f"[{line.country_publisher}]({line.country_url}), "
            f"[{line.stance_publisher}]({line.stance_url}) |"
        )
    return [
        "## Curated countries",
        "",
        (
            "These countries come from the curation of the project "
            "(`curation/actors.csv`), not from the MISP galaxy. The quoted "
            "words give the strength of each source: the first link is the page "
            "that links the group to the country, the second is the page that "
            "calls the group pro-Russian. Columns `country_url`, "
            "`country_publisher`, `country_quote`, `stance_url`, "
            "`stance_publisher` and `stance_quote` hold the same fields."
        ),
        "",
        *table,
        "",
    ]


def render_card(
    family: str,
    files: set[str],
    versions: str | None = None,
    curation: list[actors.Curation] | None = None,
    published: Iterable[str] | None = None,
) -> str:
    """The dataset card of one family.

    Args:
        family: One of `FAMILIES`.
        files: Names of the files that the commit holds. A config is declared
            only when its file is in the set.
        versions: The "Versions" section. Default: the file of the family in
            `cards/`.
        curation: The lines of the curated countries. Default: `curation/actors.csv`.
            Used only for the open card with `threat_actors.parquet` in `files`.
        published: The sources that the dataset holds, as in its `sources` table.
            Default: every source of the registry.

    Returns:
        The card, front matter first.

    Raises:
        UserError: The "Versions" section does not start with the heading
            `## Versions`.
    """
    if versions is None:
        versions = versions_path(family).read_text(encoding="utf-8")
    if not versions.lstrip().startswith(VERSIONS_HEADING):
        raise UserError(f"The Versions section of {family} must start with a heading")
    if family != ACTORS_FAMILY:
        files = files - {ACTORS_FILE}
    if curation is None and ACTORS_FILE in files:
        curation = actors.read_curation(CURATION_DIR / "actors.csv")
    curated = curated_countries(curation or []) if ACTORS_FILE in files else []
    licence, licence_url = LICENCE_LINKS[family]
    front_matter = "\n".join(
        [
            f"license: {LICENCES[family]}",
            f"pretty_name: {TITLES[family]}",
            "language:",
            "  - en",
            configs(files),
        ]
    )
    body = [
        f"# {TITLES[family]}",
        "",
        INTRO[family],
        "",
        tables_sentence(family, published),
        "",
        "- Code and pipeline: [github.com/tryph0n/hybrid-tracker](https://github.com/tryph0n/hybrid-tracker)",
        "- Live dashboard: [hybrid-tracker.onrender.com](https://hybrid-tracker.onrender.com)",
        "- Columns and values: [data dictionary](https://hybrid-tracker.readthedocs.io/en/latest/data-dictionary.html)",
        "",
        "## Sources and licence",
        "",
        (
            "Modified: unified schema. The events of each source are mapped to one "
            f"common set of columns. The data is distributed under [{licence}]"
            f"({licence_url}). Reuse must credit the original sources and the "
            "reference data:"
        ),
        "",
        *credits(family, published),
        "",
        (
            "Approximate coordinates: in the published tables, an event with a "
            "place and no coordinates gets those of the town of that name in its "
            "country, with `geo_precision` `place`, matched by name and country."
        ),
        "",
        *curated,
        *context_section(family, published),
        versions.strip(),
        "",
    ]
    return f"---\n{front_matter}\n---\n\n" + "\n".join(body)
