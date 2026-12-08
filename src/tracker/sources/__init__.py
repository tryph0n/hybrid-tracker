"""Registry of data sources."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import NoReturn

import pandas as pd

from tracker.errors import UserError
from tracker.reference import actors, geonames
from tracker.sources import cedb, eodi, eurepoc, leiden
from tracker.store import Payload


def no_date(files: Mapping[str, bytes]) -> str | None:
    """The date of the last change of a source that gives none."""
    return None


def context_only(*args: object) -> NoReturn:
    """`extract` and `normalize` of a context source, which never calls them.

    A context source is fetched and written by its own module, which
    `tracker.pipeline.ingest` calls for it (`Source.table`).
    """
    raise UserError("A context source has no extract or normalize step")


@dataclass(frozen=True)
class Source:
    """A data source: its metadata and the two steps that turn it into events."""

    title: str
    """Full name. The app shows it in the `Source` column of the Sources table and, after
    the short name, in `shown_name` (the Sources filter and the notes)."""

    short_name: str
    """Short name. The app shows it alone next to a value of this source, for example
    "EODI" in "Air (EODI); Espionage (Leiden)", on the timeline marks and in the
    `Short name` column of the Sources table, and before the title in `shown_name`."""

    kind: str
    """Either "live", for a source refreshed by the scheduled pipeline, or "static",
    for a frozen historical snapshot, re-ingested by hand."""

    homepage: str
    """Page of the dataset, shown as a link. It must appear in the README and in
    the dataset card."""

    licence: str
    """Licence name, for example "CC BY 4.0". It must appear in the README."""

    licence_page: str
    """Page that states the licence, as recorded in `docs/sources.md`."""

    family: str
    """Licence family, one of `FAMILIES`. It decides which public dataset gets
    the rows: `open` for a licence that allows a merge into a CC BY table,
    `nc` for a NonCommercial one."""

    citation: str
    """Credit line. It must appear word for word in the README and in the dataset
    card."""

    extract: Callable[[], list[Payload]]
    """Downloads the files of the source and returns them as they are served,
    with no mapping. Define it in the adapter module of the source."""

    normalize: Callable[[Mapping[str, bytes]], pd.DataFrame]
    """Maps the stored payloads (file name to bytes) to events in the unified
    schema, with no network access. Define it in the adapter module of the
    source."""

    table: str = "events"
    """Either "events", for a source whose clean table is `clean/<name>.parquet`
    with the event columns, or "context", for a source whose clean table is month
    files of another shape (`tracker.sources.stanford`). The quality check reads the
    month files of a context source and counts no event."""

    updated_by_source: Callable[[Mapping[str, bytes]], str | None] = no_date
    """Reads the date of the last change that the source gives, as a UTC ISO 8601
    text, from the stored payloads (file name to bytes), with no network access.
    Returns None when the source gives no date. It never reads an HTTP header
    that only tells when a server cache took the file. Define it in the adapter
    module of the source."""

    gap_reason: str = ""
    """A short sentence that says why the events of the source stop before today,
    shown in the note under the timeline. Set for a static source, and for a live
    source that publishes its events with a delay. Empty for a live source with
    no such delay. The "Last 30 days" tile leaves out each source that has one."""

    refresh: str = ""
    """Text of the Update column of the Sources table when the default for the
    kind ("Daily refresh" for a live source, "Frozen snapshot" for a static one)
    is wrong, for example "Monthly refresh"."""


@dataclass(frozen=True)
class Reference:
    """Reference data: a file that the build reads to complete events.

    It is not an event source. It has no clean table, no row in the Sources
    table of the app and none in the published `sources` tables, but it needs a
    recorded licence and a credit like a source does.
    """

    title: str
    """Name of the dataset."""

    homepage: str
    """Page of the dataset. It must appear in the README and in the dataset
    card."""

    licence: str
    """Licence name. It must appear in the README."""

    licence_url: str
    """Page of the licence text. It must appear in the README."""

    licence_page: str
    """Page that states the licence, as recorded in `docs/sources.md`."""

    family: str
    """Licence family, one of `FAMILIES`."""

    citation: str
    """Credit line. It must appear word for word in the README and in the dataset
    card."""

    extract: Callable[[], list[Payload]]
    """Downloads the files of the dataset and returns them as they are served.
    Define it in the module of the dataset."""


FAMILIES = ("open", "nc")

ACTORS_FAMILY = "open"
"""The family whose dataset holds the `threat_actors` table."""

DATASETS = {
    "open": "sam-bot/europe-hybrid-incidents",
    "nc": "sam-bot/europe-hybrid-incidents-nc",
}
"""Hugging Face dataset of each licence family."""

CONTEXT_TABLES = {"stanford": "gnss_interference"}
"""Folder of the month files of each context source in a published dataset."""


SOURCES = {
    "eodi": Source(
        title="European Observatory of Drone Incidents",
        short_name="EODI",
        kind="live",
        homepage="https://droneobservatory.eu",
        licence="CC BY 4.0",
        licence_page="https://droneobservatory.eu/en",
        family="open",
        citation=(
            "Lucas Alaniz Pintos, European Observatory of Drone Incidents "
            "(EODI): drone incidents in Europe."
        ),
        extract=eodi.ADAPTER.extract,
        normalize=eodi.ADAPTER.normalize,
        updated_by_source=eodi.ADAPTER.updated_by_source,
    ),
    "leiden": Source(
        title="Russian Operations Against Europe Dataset, 2022-2025",
        short_name="Leiden",
        kind="static",
        homepage=leiden.DATASET_URL,
        licence="CC BY 4.0",
        licence_page="https://doi.org/10.7910/DVN/TQ0FMQ",
        family="open",
        citation=(
            "Bart Schuurman, Russian Operations Against Europe Dataset, "
            "2022-2025, Harvard Dataverse, V4."
        ),
        extract=leiden.ADAPTER.extract,
        normalize=leiden.ADAPTER.normalize,
        updated_by_source=leiden.ADAPTER.updated_by_source,
        gap_reason="The dataset covers 2022 to 2025.",
    ),
    "eurepoc": Source(
        title="EuRepoC, Global Dataset of Cyber Incidents",
        short_name="EuRepoC",
        kind="static",
        homepage=eurepoc.DOI_URL,
        licence="CC BY-NC 4.0",
        licence_page="https://zenodo.org/records/14965395",
        family="nc",
        citation=(
            "Zettl-Schabath, K., Bund, J., Müller, M., Borrett, C., Hemmelskamp, "
            "J., Alibegovic, A., Bajra, E., Jazxhi, A., Kellenter, E., Sachs, A., "
            "& Shelley, C. (2025). Global Dataset of Cyber Incidents (Version "
            "1.3.2) [Dataset]. European Repository of Cyber Incidents. "
            "https://doi.org/10.5281/zenodo.14965395"
        ),
        extract=eurepoc.ADAPTER.extract,
        normalize=eurepoc.ADAPTER.normalize,
        updated_by_source=eurepoc.ADAPTER.updated_by_source,
        gap_reason="Its newer data are not yet fully reviewed by EuRepoC.",
    ),
    # The University of Maryland database said yes on 2 December 2026
    # (docs/permissions.md). Granted: non-commercial use, credit to the site in
    # each record, written reports cite the paper named on the home page, no
    # commercial use. So the family is nc.
    "cedb": Source(
        title="University of Maryland, Cyber Events Database",
        short_name="CEDB",
        kind="live",
        homepage="https://cybereventsdatabase.org",
        licence="Non-commercial use, by written permission of 2 December 2026",
        licence_page=(
            "https://github.com/tryph0n/hybrid-tracker/blob/main/docs/permissions.md"
        ),
        family="nc",
        citation=(
            "University of Maryland, Center for Governance of Technology and "
            "Systems (GoTech), Cyber Events Database, "
            "https://cybereventsdatabase.org. Cite: Harry, C., & Gallagher, N. "
            "(2018). Classifying cyber events. Journal of Information Warfare, "
            "17(3), 17-31."
        ),
        extract=cedb.ADAPTER.extract,
        normalize=cedb.ADAPTER.normalize,
        updated_by_source=cedb.ADAPTER.updated_by_source,
        gap_reason=(
            "It publishes the events of a month about two weeks after the month ends."
        ),
        refresh="Monthly refresh",
    ),
    "stanford": Source(
        title="Stanford GNSS interference",
        short_name="Stanford",
        kind="live",
        homepage="https://rfi.stanford.edu",
        licence="CC BY-NC 4.0",
        licence_page="https://rfi.stanford.edu/resources",
        family="nc",
        citation="Source: Stanford GPS Lab, rfi.stanford.edu.",
        extract=context_only,
        normalize=context_only,
        table="context",
    ),
}


def family_sources(family: str, names: Iterable[str] | None = None) -> list[str]:
    """Keys of the sources whose rows the public dataset of `family` holds.

    The `open` family holds `open` sources. The `nc` family holds every source.

    Args:
        family: One of `FAMILIES`.
        names: The sources that are published. Default: every source of the
            registry.
    """
    kept = set(SOURCES if names is None else names)
    return [
        name
        for name, source in SOURCES.items()
        if name in kept and (family == "nc" or source.family == family)
    ]


REFERENCES = {
    geonames.SOURCE: Reference(
        title="GeoNames populated places (cities500)",
        homepage="https://www.geonames.org",
        licence="CC BY 4.0",
        licence_url="https://creativecommons.org/licenses/by/4.0/",
        licence_page="https://download.geonames.org/export/dump/readme.txt",
        family="open",
        citation=(
            "GeoNames, https://www.geonames.org: place names and coordinates, "
            "filtered to populated places. Provided as is, without warranty."
        ),
        extract=geonames.extract,
    ),
    actors.SOURCE: Reference(
        title="MISP galaxy, threat-actor cluster",
        homepage="https://github.com/MISP/misp-galaxy",
        licence="CC0 1.0",
        licence_url="https://creativecommons.org/publicdomain/zero/1.0/",
        licence_page="https://github.com/MISP/misp-galaxy/blob/main/LICENSE.md",
        family="open",
        citation=(
            "MISP galaxy (MISP Project / CIRCL), threat-actor cluster: names, "
            "aliases and countries of threat groups, "
            "https://github.com/MISP/misp-galaxy."
        ),
        extract=actors.extract,
    ),
}
"""Reference datasets by key. Each one is a raw store source with payloads and
no clean table."""
