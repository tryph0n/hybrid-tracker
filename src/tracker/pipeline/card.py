"""Text of the dataset cards: licences, titles, intro, credits and the sections on the context tables.

`render_card` puts these parts together with the "Versions" section of
`cards/versions-<family>.md`.
"""

from collections.abc import Iterable
from pathlib import Path

from tracker.addresses import SITE_URL
from tracker.errors import UserError
from tracker.layout import (
    ACTORS_FILE,
    EVENTS_CSV_FILE,
    EVENTS_FILE,
    GNSS_LAYER_FILE,
    QUALITY_FILE,
    SOURCES_FILE,
)
from tracker.paths import CARDS_DIR, CURATION_DIR
from tracker.reference import actors
from tracker.schema import SCHEMA_VERSION, SCOPE_START
from tracker.sources import (
    CONTEXT_TABLES,
    DATASETS,
    DOCS_URL,
    ERROR_FORM_URL,
    LICENSE_URL,
    MAINTAINER,
    REPOSITORY_URL,
    SOURCES,
    credit_lines,
    dataset_url,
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


DICTIONARY_URL = DOCS_URL + "data-dictionary.html"
LOAD_URL = DOCS_URL + "load-the-data.html"
OTHER_FAMILY = {"open": "nc", "nc": "open"}
OTHER_LICENCE_NOTE = {
    "open": "CC BY-NC 4.0, which also holds the rows of the NonCommercial sources",
    "nc": "CC BY 4.0, with the rows under CC BY 4.0 only",
}
VERSIONS_HEADING = "## Versions"

TITLES = {
    "open": "Europe Hybrid Incidents",
    "nc": "Europe Hybrid Incidents (NonCommercial)",
}

TAGS = {
    "open": [
        "drones",
        "europe",
        "hybrid-threats",
        "sabotage",
        "disinformation",
        "osint",
        "open-data",
    ],
    "nc": [
        "drones",
        "europe",
        "hybrid-threats",
        "sabotage",
        "disinformation",
        "osint",
        "cybersecurity",
    ],
}
"""Tags of the card of each family. `open-data` is in the open card only, because
a NonCommercial licence does not allow use for any purpose; `cybersecurity` is in
the NonCommercial card only, because the open dataset has no cyber event."""

CARD_YEAR = 2026
"""Year of the first upload of both datasets, for the citation."""

INTRO = {
    "open": (
        "Drone incidents, sabotage and other events in Europe since 2022, "
        "compiled from open datasets into one event table."
    ),
    "nc": (
        "Drone incidents, sabotage, cyber incidents and other events in Europe "
        "since 2022 (and a few cyber campaigns that began earlier and were still "
        "active in 2022), compiled from open and NonCommercial datasets into one "
        "event table. It holds every row of the [open dataset]"
        f"({dataset_url('open')}) "
        "and the rows of the sources whose licence forbids commercial use."
    ),
}


def intro_sentence(family: str) -> str:
    """The first sentence of the introduction of one card, as a plain sentence."""
    return INTRO[family].split(". ")[0].rstrip(".") + "."


def versions_path(family: str) -> Path:
    """Path of the file that holds the "Versions" section of one family."""
    return CARDS_DIR / f"versions-{family}.md"


CONTEXT_ROWS = {
    stanford.SOURCE: "one row per cell and day",
    euvsdisinfo.SOURCE: "one row per case",
}
"""What a row of each context table is, for the `Tables` section of the card."""

CONTEXT_ROW_NAMES = {
    stanford.SOURCE: "GNSS interference cells",
    euvsdisinfo.SOURCE: "disinformation cases",
}
"""The rows of each context table as a plural, for the "Personal information" section."""


def join_names(names: list[str]) -> str:
    """The names as text: "A", "A and B", "A, B and C"."""
    return ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1]


def context_sources(family: str, published: Iterable[str] | None) -> list[str]:
    """Keys of the context sources that the card holds, each with its own table."""
    return [
        name
        for name in family_sources(family, published)
        if SOURCES[name].table == "context"
    ]


def tables_section(
    family: str, files: set[str], published: Iterable[str] | None
) -> list[str]:
    """The "Tables" section: one row per table, the update rule and the schema version.

    Each row follows what the commit holds: the context tables of the published
    sources, `quality` and `threat_actors` only when their file is in `files`.
    A context source has a row in `sources` and none in `events`.
    """
    held = family_sources(family, published)
    context = context_sources(family, published)
    event_names = join_names(
        [SOURCES[name].short_name for name in held if name not in context]
    )
    every_name = join_names([SOURCES[name].short_name for name in held])
    events_files = f"`{EVENTS_FILE}`"
    if EVENTS_CSV_FILE in files:
        events_files += f", `{EVENTS_CSV_FILE}`"
    rows = [
        ("`events`", "one row per event", event_names, events_files),
        *[
            (
                f"`{CONTEXT_TABLES[name]}`",
                f"{CONTEXT_ROWS[name]}; it has no event",
                SOURCES[name].short_name,
                f"`{CONTEXT_TABLES[name]}/<YYYY>-<MM>.parquet`",
            )
            for name in context
        ],
        ("`sources`", "one row per published source", every_name, f"`{SOURCES_FILE}`"),
    ]
    if QUALITY_FILE in files:
        rows.append(
            (
                "`quality`",
                "one row per source and per run",
                "the pipeline",
                f"`{QUALITY_FILE}`",
            )
        )
    if ACTORS_FILE in files:
        rows.append(
            (
                "`threat_actors`",
                "one row per threat group, with its aliases and country",
                "the MISP galaxy and the curation of the project",
                f"`{ACTORS_FILE}`",
            )
        )
    if GNSS_LAYER_FILE in files:
        rows.append(
            (
                "`gnss_layer`",
                "one row per period and GNSS interference cell",
                SOURCES[stanford.SOURCE].short_name,
                f"`{GNSS_LAYER_FILE}`",
            )
        )
    lines = [
        "## Tables",
        "",
        "| Table | One row is | Source | Files |",
        "| --- | --- | --- | --- |",
    ]
    lines += [
        f"| {table} | {row} | {origin} | {names} |"
        for table, row, origin, names in rows
    ]
    lines.append("")
    if EVENTS_CSV_FILE in files:
        lines += [
            (
                f"`{EVENTS_CSV_FILE}` holds the same rows and columns as "
                f"`{EVENTS_FILE}`. The dataset viewer shows the Parquet file only."
            ),
            "",
        ]
    lines += [
        (
            "The pipeline runs once a day and publishes the new data. The column "
            "`kind` of `sources` says for each source whether it is `live`, "
            "refreshed by the scheduled pipeline, or `static`, a frozen snapshot "
            "changed by hand."
        ),
        "",
        f"Schema version: {SCHEMA_VERSION} (see [Versions](#versions)).",
        "",
    ]
    return lines


def full_interval_days() -> str:
    """The days between two full reads of EUvsDisinfo, as "N or N + 1 days".

    A run does a full read when the newest one started `FULL_INTERVAL` ago or
    more, and a daily run that starts a few minutes earlier than the previous
    one reaches the interval one day later.
    """
    days = euvsdisinfo.FULL_INTERVAL.days
    return f"{days} or {days + 1} days"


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
            "aircraft-hours, not distinct aircraft. "
            f"The last {stanford.RECHECK_DAYS} days of the table "
            "may still change: each run fetches these days again, stores a day "
            "again only when the file of the source changed, and the table "
            "takes the newest stored file of each day. The table `gnss_layer` "
            "gives, for each period of the filter of the app, from one month to all "
            "time, the share of aircraft-hours with low navigation quality in "
            "each cell, with the two counts that the share comes from and the number "
            "of days with a row for the cell. The columns and the "
            f"rest of the rules are in the [data dictionary]({DICTIONARY_URL}"
            "#gnss-interference)."
        ),
        "",
    ]


def disinformation_section() -> list[str]:
    """The card section on the table of disinformation cases."""
    source = SOURCES[euvsdisinfo.SOURCE]
    start = SCOPE_START
    return [
        "## Disinformation cases",
        "",
        (
            f"The table `{euvsdisinfo.TABLE}` is a context table, not a list of "
            "events. A row is a case that EUvsDisinfo records as disinformation: "
            "a published claim, not an incident. It has no event row and no "
            "point on the map. The columns are `case_id`, `day`, "
            "`countries_discussed`, `title` and `url`; they are in the "
            f"[data dictionary]({DICTIONARY_URL}#disinformation-cases)."
        ),
        "",
        (
            "- `countries_discussed` holds the countries that the claim is "
            "about, not the place of an attack. `Baltic states` gives three codes, "
            "and a part of Georgia (`Georgian region of Abkhazia`) gives the "
            "code of Georgia. Any other region (for example `EU`) and a former "
            "state (for example `USSR`) give no code, so a case that names only "
            "these has an empty cell."
        ),
        (
            "- `title` is the headline of the case as EUvsDisinfo writes it. It "
            "sums up a claim that EUvsDisinfo records as disinformation, and it "
            "is not a statement of fact."
        ),
        (
            f"- The table holds the cases dated from {start.day} {start:%B} "
            f"{start.year}. Each run reads the last {euvsdisinfo.HEAD_DAYS} days "
            f"again, and a full read reads every case again every {full_interval_days()}, "
            "so the rows may still change."
        ),
        "",
        "Two limits:",
        "",
        (
            "1. A case that EUvsDisinfo removes stays in the table, and a case "
            f"dated before the last {euvsdisinfo.HEAD_DAYS} days that it edits keeps "
            "its stored version, until the next complete full read: every "
            f"{full_interval_days()}, longer when a full read fails, which the "
            "alert shows."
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


def links_section(family: str) -> list[str]:
    """The "Links" section: the other dataset, the dashboard, the docs, the code and the error form."""
    other = OTHER_FAMILY[family]
    return [
        "## Links",
        "",
        (
            f"- Other dataset: [{DATASETS[other]}]({dataset_url(other)}), "
            f"{OTHER_LICENCE_NOTE[family]}."
        ),
        (
            f"- Front page: [tryph0n.github.io/hybrid-tracker]({SITE_URL}), maps and "
            "charts of these data, with the link to the dashboard."
        ),
        (
            f"- Documentation: [hybrid-tracker.readthedocs.io]({DOCS_URL}), with the "
            f"[data dictionary]({DICTIONARY_URL}) (columns and values) and the "
            f"[high-level design]({DOCS_URL}high-level-design.html) (how the data "
            "is made)."
        ),
        (
            f"- Code and pipeline: [github.com/tryph0n/hybrid-tracker]({REPOSITORY_URL}) "
            f"(Apache 2.0, [licence]({LICENSE_URL}))."
        ),
        (
            f"- Report an error in the data: [error form]({ERROR_FORM_URL}), for a "
            "value that is wrong or missing. It needs a GitHub account."
        ),
        "",
    ]


def quick_start_section(family: str, files: set[str]) -> list[str]:
    """The "Quick start" section: pandas on `events`, DuckDB on a table of month files."""
    dataset = DATASETS[family]
    lines = [
        "## Quick start",
        "",
        "To count incidents, read `events` and keep the rows where `is_canonical` is true:",
        "",
        "```python",
        "import pandas as pd",
        "",
        f'events = pd.read_parquet("hf://datasets/{dataset}/{EVENTS_FILE}")',
        'print(len(events[events["is_canonical"]]))',
        "```",
        "",
    ]
    tables = sorted({name.split("/")[0] for name in files if "/" in name})
    if tables:
        lines += [
            f"To count the rows of the table `{tables[0]}` (month files), use a glob:",
            "",
            "```python",
            "import duckdb",
            "",
            "print(duckdb.sql(",
            f"    \"SELECT count(*) FROM 'hf://datasets/{dataset}/{tables[0]}/*.parquet'\"",
            ").fetchall())",
            "```",
            "",
        ]
    lines += [
        (
            "`main` holds the newest data, which changes at each run. A tag "
            f"(`@v<version>` after the dataset id, as in `{dataset}@v<version>`) "
            "gives one upload of that version, as the Versions section says, not "
            "the newest rows."
        ),
        "",
        (
            f"[Load the data]({LOAD_URL}) gives the other ways to read the files, "
            "and says when to use a tag."
        ),
        "",
    ]
    return lines


LIMITS = [
    (
        (
            "A reported incident is not a confirmed one, and a confirmed one is not "
            "an attribution: `event_status`, `drone_presence`, `actors` and "
            "`attribution` are separate fields. `drone_presence` says whether an "
            "authority attributes the incident to a drone, and is empty for a source "
            "with no such field."
        ),
        "reading-the-data",
    ),
    (
        (
            "To count incidents, count the rows where `is_canonical` is true. Counts "
            "are de-duplicated across sources. Inside one source, only rows of the "
            "Cyber Events Database, which is in the NonCommercial dataset, are "
            "joined, by a person."
        ),
        "cluster-columns",
    ),
    (
        (
            "`cluster_id` can differ between the two datasets for one incident: do "
            "not join the datasets on it."
        ),
        "cluster-columns",
    ),
    (
        (
            "Each source has its own coverage period, and some dates are to the month "
            "or the year only (`date_precision`)."
        ),
        "reading-the-data",
    ),
    (
        (
            "Coordinates can be approximate. Only a row with `geo_precision` `place`, "
            'no coordinates, a place that reads "Name, Country" and one country code '
            "gets the coordinates of the GeoNames town of that name in that country. "
            "When no town matches, `lat` and `lon` stay empty. An event with only a "
            "region gets no coordinates."
        ),
        "columns",
    ),
]
"""Limits of the data: the line of the card and the anchor of the data dictionary."""


def limits_section() -> list[str]:
    """The "Before you use the data" section: one line per limit, with its dictionary link."""
    return [
        "## Before you use the data",
        "",
        *[
            f"- {text} [Data dictionary]({DICTIONARY_URL}#{anchor})."
            for text, anchor in LIMITS
        ],
        "",
    ]


def modified_lines(family: str, published: Iterable[str] | None) -> list[str]:
    """The list of the changes that the project makes, one line per kind of data held.

    CC BY asks to indicate that the licensed material was modified.
    """
    held = family_sources(family, published)
    lat, lon = stanford.LAT_RANGE, stanford.LON_RANGE
    lines = [
        (
            "- Events: the events of each source are mapped to one common set of "
            "columns, and the build adds the cluster columns that group the rows "
            "of one incident."
        )
    ]
    if euvsdisinfo.SOURCE in held:
        lines.append(
            "- EUvsDisinfo cases: the cases keep only the id, the day, the "
            "countries that the claim is about (as country codes), the title and "
            "the link."
        )
    if stanford.SOURCE in held:
        lines.append(
            "- Stanford GNSS interference: only the cells whose centre is in "
            f"latitude {lat[0]:.0f} to {lat[1]:.0f} and longitude {lon[0]:.0f} to "
            f"{lon[1]:.0f} are kept, a row with no aircraft is left out, the "
            "columns get new names and `low_quality_percent` is added. The daily "
            "counts are those of the source, not a sum made by the project."
        )
    return lines


def personal_information_section(
    family: str, published: Iterable[str] | None, files: Iterable[str]
) -> list[str]:
    """The "Personal information" section: what the data records about persons.

    The sentence on the Leiden rows is there only when the dataset holds Leiden.
    The list of rows names the context tables that the card holds.
    """
    leiden = "leiden" in family_sources(family, published)
    title = (
        "- `title`, in `events` and in `disinformation_cases`, is the text of "
        "the source. Some titles name persons: mostly heads of state and "
        "government and other public figures."
    )
    if leiden:
        title += (
            " In some Leiden rows of both datasets, the title names persons in a "
            "case, as the authors of an act or as arrested, detained or suspected, "
            "by first name and the initial of the surname, sometimes with their age."
        )
    rows = join_names(
        [
            "events",
            *[CONTEXT_ROW_NAMES[name] for name in context_sources(family, published)],
            "sources",
            *(["runs"] if QUALITY_FILE in files else []),
            *(["threat groups"] if ACTORS_FILE in files else []),
        ]
    )
    return [
        "## Personal information",
        "",
        f"No column records data about a person: the rows are {rows}.",
        "",
        title,
        (
            "- `attributed_by` names who made the link: an authority, an office, "
            "or a source dataset with its authors."
        ),
        "",
    ]


def citation_section(family: str) -> list[str]:
    """The "Citation" section: a BibTeX block, the credit of the sources and the commit."""
    dataset = DATASETS[family]
    key = dataset.split("/")[1].replace("-", "_")
    return [
        "## Citation",
        "",
        "```bibtex",
        f"@misc{{{key},",
        f"  author = {{{MAINTAINER}}},",
        f"  title = {{{TITLES[family]}}},",
        f"  year = {{{CARD_YEAR}}},",
        f"  url = {{{dataset_url(family)}}},",
        f"  note = {{Schema version {SCHEMA_VERSION}}}",
        "}",
        "```",
        "",
        'A reuse must credit the sources too, as "Sources and licence" lists them.',
        "",
        (
            "The rows change at each run. To get the same rows again, give the "
            "commit of the dataset that you read."
        ),
        "",
    ]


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
    if GNSS_LAYER_FILE in files:
        entries.append(("gnss_layer", GNSS_LAYER_FILE))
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
            Used only with `threat_actors.parquet` in `files`.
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
    if curation is None and ACTORS_FILE in files:
        curation = actors.read_curation(CURATION_DIR / actors.CURATION_FILE)
    curated = curated_countries(curation or []) if ACTORS_FILE in files else []
    licence, licence_url = LICENCE_LINKS[family]
    front_matter = "\n".join(
        [
            f"license: {LICENCES[family]}",
            f"pretty_name: {TITLES[family]}",
            "language:",
            "  - en",
            "tags:",
            *[f"  - {tag}" for tag in TAGS[family]],
            configs(files),
        ]
    )
    body = [
        f"# {TITLES[family]}",
        "",
        INTRO[family],
        "",
        *links_section(family),
        *tables_section(family, files, published),
        *quick_start_section(family, files),
        *limits_section(),
        "## Sources and licence",
        "",
        (
            f"The data is distributed under [{licence}]({licence_url}). The project "
            "changes the data of the sources:"
        ),
        "",
        *modified_lines(family, published),
        "",
        "Reuse must credit the original sources and the reference data:",
        "",
        *credit_lines(family, published),
        "",
        *curated,
        *context_section(family, published),
        *personal_information_section(family, published, files),
        *citation_section(family),
        versions.strip(),
        "",
    ]
    return f"---\n{front_matter}\n---\n\n" + "\n".join(body)
