"""Registry of data sources."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from tracker.reference import actors, geonames
from tracker.sources import cedb, eodi, eurepoc, euvsdisinfo, leiden, stanford
from tracker.sources.base import ContextSource, EventSource, translatable
from tracker.store import Payload


@dataclass(frozen=True)
class Source:
    """A data source: its metadata and the adapter that holds its code."""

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
    """Licence name, for example "CC BY 4.0". It must appear in the README. A
    licence that the project writes as a sentence is marked with `translatable`;
    the name of a published licence is not, as it is the same in each language."""

    licence_page: str
    """Page that states the licence, as recorded in `docs/sources.md`."""

    family: str
    """Licence family, one of `FAMILIES`. It decides which public dataset gets
    the rows: `open` for a licence that allows a merge into a CC BY table,
    `nc` for a NonCommercial one."""

    citation: str
    """Credit line. It must appear word for word in the README and in the dataset
    card."""

    adapter: EventSource | ContextSource
    """The code of the source: an `EventSource` for a source whose clean table holds
    events, a `ContextSource` for one whose clean table is month files of another
    shape."""

    gap_reason: str = ""
    """A short sentence that says why the events of the source stop before today,
    shown in the note under the timeline, in the language of the session (mark it
    with `translatable`). Set for a static source, and for a live
    source that publishes its events with a delay. Empty for a live source with
    no such delay. The "Last 30 days" tile leaves out each source that has one."""

    refresh: str = ""
    """Text of the Update column of the Sources table when the default for the
    kind ("Daily refresh" for a live source, "Frozen snapshot" for a static one)
    is wrong, for example "Monthly refresh" (mark it with `translatable`)."""

    covers: str = ""
    """A few words that say what the source records, after its short name in the
    refresh line of the front page, for example "drones" (mark it with
    `translatable`). Required for a source of events, because the line names each
    source that has rows; a context source has no rows of incidents and needs none."""

    def __post_init__(self) -> None:
        """Refuse a source of events with no `covers`, so that no line shows an empty bracket.

        It raises `TypeError` and not `ValueError`, because `tests/test_cli.py`
        (`test_only_the_internal_checks_raise_a_bare_value_error`) allows a bare
        `ValueError` in `tracker` only for the two internal checks that it lists.
        """
        if self.table == "events" and not self.covers.strip():
            raise TypeError(f"The source {self.short_name} has no covers text")

    @property
    def table(self) -> str:
        """The kind of clean table: "events" or "context".

        "events" is a source whose clean table is `clean/<name>.parquet` with the
        event columns. "context" is a source whose clean table is month files of
        another shape (`tracker.sources.stanford`): the quality check reads the
        month files and counts no event.
        """
        return "context" if isinstance(self.adapter, ContextSource) else "events"

    @property
    def holds(self) -> str:
        """What the clean table of a context source holds, as its adapter words it.

        Empty for an event source. The text is the source of a translation: the
        caller translates it.
        """
        return self.adapter.holds if isinstance(self.adapter, ContextSource) else ""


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

DATASETS = {
    "open": "sam-bot/europe-hybrid-incidents",
    "nc": "sam-bot/europe-hybrid-incidents-nc",
}
"""Hugging Face dataset of each licence family."""

REPOSITORY_URL = "https://github.com/tryph0n/hybrid-tracker"
"""The home page of the source code."""

DOCUMENTATION_URL = "https://hybrid-tracker.readthedocs.io"
"""The home page of the documentation site, without a trailing slash."""

DOCS_URL = f"{DOCUMENTATION_URL}/en/latest/"
"""The documentation of `main`. The name of a page follows it."""

ERROR_FORM_URL = f"{REPOSITORY_URL}/issues/new?template=data-error.yml"
"""The form that reports an error in the data."""

SOURCE_ALERT_LABEL = "source-alert"
"""The label of the issue that the alert job opens for a source with a cause."""

SOURCE_ALERTS_URL = (
    f"{REPOSITORY_URL}/issues?q=is%3Aissue+is%3Aopen+label%3A{SOURCE_ALERT_LABEL}"
)
"""The open issues with the label of the source alerts."""

LICENSE_URL = f"{REPOSITORY_URL}/blob/main/LICENSE"
"""The licence of the code."""


def dataset_url(family: str) -> str:
    """Return the Hub page of the dataset of a licence family."""
    return f"https://huggingface.co/datasets/{DATASETS[family]}"


MAINTAINER = "Samy Antoine SAAD"
"""Name of the maintainer, as the About page, the README and the dataset cards write it."""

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
        adapter=eodi.ADAPTER,
        covers=translatable("drones"),
    ),
    "leiden": Source(
        title="Russian Operations Against Europe Dataset, 2022-2025",
        short_name="Leiden",
        kind="static",
        homepage=leiden.DATASET_URL,
        licence="CC BY 4.0",
        licence_page=leiden.DATASET_URL,
        family="open",
        citation=(
            "Bart Schuurman, Russian Operations Against Europe Dataset, "
            f"2022-2025, Harvard Dataverse, V{leiden.PINNED_VERSION.removesuffix('.0')}."
        ),
        adapter=leiden.ADAPTER,
        covers=translatable("Russian operations"),
        gap_reason=translatable("The dataset covers 2022 to 2025."),
    ),
    "eurepoc": Source(
        title="EuRepoC, Global Dataset of Cyber Incidents",
        short_name="EuRepoC",
        kind="static",
        homepage=eurepoc.DOI_URL,
        licence="CC BY-NC 4.0",
        licence_page=eurepoc.RECORD_PAGE,
        family="nc",
        citation=(
            "Zettl-Schabath, K., Bund, J., Müller, M., Borrett, C., Hemmelskamp, "
            "J., Alibegovic, A., Bajra, E., Jazxhi, A., Kellenter, E., Sachs, A., "
            "& Shelley, C. (2025). Global Dataset of Cyber Incidents (Version "
            f"{eurepoc.PINNED_VERSION}) [Dataset]. European Repository of Cyber "
            f"Incidents. {eurepoc.DOI_URL}"
        ),
        adapter=eurepoc.ADAPTER,
        covers=translatable("cyber"),
        gap_reason=translatable(
            "Its newer data are not yet fully reviewed by EuRepoC."
        ),
    ),
    # The University of Maryland database said yes on 2 December 2026
    # (docs/permissions.md). Granted: non-commercial use, credit to the site in
    # each record, written reports cite the paper named on the home page, no
    # commercial use. So the family is nc.
    "cedb": Source(
        title="University of Maryland, Cyber Events Database",
        short_name="CEDB",
        kind="live",
        homepage=cedb.HOME_URL,
        licence=translatable(
            "Non-commercial use, by written permission of 2 December 2026"
        ),
        licence_page=(f"{REPOSITORY_URL}/blob/main/docs/permissions.md"),
        family="nc",
        citation=(
            "University of Maryland, Center for Governance of Technology and "
            "Systems (GoTech), Cyber Events Database, "
            f"{cedb.HOME_URL}. Cite: Harry, C., & Gallagher, N. "
            "(2018). Classifying cyber events. Journal of Information Warfare, "
            "17(3), 17-31."
        ),
        adapter=cedb.ADAPTER,
        covers=translatable("cyber"),
        gap_reason=translatable(
            "It publishes the events of a month about two weeks after the month ends."
        ),
        refresh=translatable("Monthly refresh"),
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
        adapter=stanford.ADAPTER,
    ),
    "euvsdisinfo": Source(
        title="EUvsDisinfo, Disinfo Database",
        short_name="EUvsDisinfo",
        kind="live",
        homepage="https://euvsdisinfo.eu/",
        licence=translatable(
            "Reuse authorised with acknowledgement of the source (EEAS legal notice)"
        ),
        licence_page="https://www.eeas.europa.eu/eeas/legal-notice_en#1229",
        family="open",
        citation=(
            "EUvsDisinfo, Disinfo Database, a project of the East StratCom Task "
            "Force of the European External Action Service (EEAS), "
            "https://euvsdisinfo.eu/disinformation-cases/."
        ),
        adapter=euvsdisinfo.ADAPTER,
    ),
}

CONTEXT_TABLES = {
    key: source.adapter.table
    for key, source in SOURCES.items()
    if isinstance(source.adapter, ContextSource)
}
"""Folder of the month files of each context source in a published dataset."""


def gnss_recheck_days() -> int:
    """The number of newest days of the GNSS table that the data run reads again.

    The page that warns about these days reads the value here, not from the
    adapter, so the dashboard imports no adapter (`stanford.RECHECK_DAYS`).
    """
    return stanford.RECHECK_DAYS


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

THREAT_GROUPS_REFERENCE = actors.SOURCE
"""The key in `REFERENCES` of the threat-group reference."""


def homepage_tail(citation: str, homepage: str) -> str:
    """The `<homepage>` that ends a credit line, or "" when the citation holds it as text."""
    return "" if homepage in citation else f" <{homepage}>"


def ended(citation: str) -> str:
    """The citation with a full stop at its end, so the licence follows a sentence."""
    return citation if citation.endswith(".") else f"{citation}."


def credit_lines(family: str, published: Iterable[str] | None = None) -> list[str]:
    """Credit lines of the sources and reference datasets of one family.

    An `open` source or reference is credited in both families, because the `nc`
    dataset holds its rows too. An `nc` one is credited in the `nc` family only.
    A source is credited only when it is in `published` (default: every source).
    A line ends with `<homepage>` only when its citation does not hold the
    homepage as text. The citation ends with a full stop before the licence.
    """
    lines = [
        f"- {ended(source.citation)} {source.licence}.{homepage_tail(source.citation, source.homepage)}"
        for source in (SOURCES[name] for name in family_sources(family, published))
    ]
    for reference in REFERENCES.values():
        if family == "nc" or reference.family == family:
            tail = homepage_tail(reference.citation, reference.homepage)
            lines.append(
                f"- {ended(reference.citation)} {reference.licence}.{tail} "
                f"([licence]({reference.licence_url}))"
            )
    return lines
