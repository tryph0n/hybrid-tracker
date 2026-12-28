"""The sources that wait for a permission and those that the project does not use.

The image of the app holds no docs, so this module repeats the last two sections of the
register of the sources, `docs/sources.md`. After a change of the register, change the
same row here: `tests/test_unused_sources.py` fails until the two agree.

The headings, definitions, names, terms and reasons are the Markdown text of the
register, copied as it is. The page shows them as quotes in English in each language, so
they are not in the catalogue. Only the names of the columns and the dates follow the
language of the page.
"""

import re
from dataclasses import dataclass
from datetime import date

import pandas as pd

from tracker.display import formats
from tracker.display.i18n import LazyString, gettext, lazy_gettext
from tracker.sources import DOCS_URL

CHECKED_LABEL = lazy_gettext("Checked")
"""The name of the column that holds the date of the check of each source."""


@dataclass(frozen=True)
class UnusedSource:
    """One row of the register, in its words."""

    name: str
    """The cell "Source"."""

    reason: str
    """The cell "Reason", or the cell "Terms today" of a source that waits for a permission."""

    checked: date | None
    """The date of the cell "Checked", or None when it says "not checked"."""


@dataclass(frozen=True)
class SourceGroup:
    """One section of the register, in its words."""

    heading: str
    """The heading of the section."""

    definition: str
    """The text between the heading and the table, on one line."""

    reason_label: LazyString
    """The name of the column that holds the `reason` of each source."""

    sources: tuple[UnusedSource, ...]
    """The rows of the table, in order."""


SOURCE_GROUPS = (
    SourceGroup(
        heading="Waiting for permission",
        definition=(
            "The project asked these sources for a permission and has no answer yet. "
            "It collects nothing from them. [Permission requests](permissions.md) "
            "gives the date of each request."
        ),
        reason_label=lazy_gettext("Terms today"),
        sources=(
            UnusedSource(
                "ISD, Authoritarian Interference Tracker",
                "[No bulk republication without written permission](https://interference.isdglobal.org/terms)",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Washington Institute, Iranian External Operations",
                "[All rights reserved](https://www.washingtoninstitute.org/about/rights-permissions)",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Freedom House, transnational repression (no data file; database on request)",
                "[No redistribution without written permission](https://freedomhouse.org/about-us/content-permissions)",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "GPSJam", "[None stated](https://gpsjam.org/about)", date(2026, 11, 24)
            ),
        ),
    ),
    SourceGroup(
        heading="Not used",
        definition=(
            "The project takes no data from these sources. An official feed publishes "
            "press releases and reports, not a table of incidents, so a person would "
            "have to review each item. [Decision record "
            "0008](decisions/0008-no-news-pipeline.md) says why the project does no "
            "such review."
        ),
        reason_label=lazy_gettext("Reason"),
        sources=(
            UnusedSource(
                "Council of the EU, press releases", "Official feed", date(2026, 11, 24)
            ),
            UnusedSource(
                "US Department of Justice, press releases",
                "Official feed",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "NCSC UK, news and threat reports", "Official feed", date(2026, 11, 24)
            ),
            UnusedSource(
                "CERT-FR, threat and incident reports",
                "Official feed",
                date(2026, 11, 24),
            ),
            UnusedSource("NCSC-NL, news", "Official feed", date(2026, 11, 24)),
            UnusedSource(
                "CERT-EU, threat intelligence", "Official feed", date(2026, 11, 24)
            ),
            UnusedSource(
                "EU Financial Sanctions Files",
                "Its rows name people, not incidents",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "German federal prosecutor",
                "Official site with no feed",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "CISA and OFAC (United States)",
                "Official sites; they blocked the automated check",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Nordic, Baltic, Polish and Czech services",
                "Official sites, not read",
                None,
            ),
            UnusedSource(
                "Sahaidachnyi Security Center, Everywhere War tracker",
                "Permission refused on 8 December 2026",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "EBU Eurovision News Spotlight, map of hybrid-war incidents",
                "No download; no request sent",
                date(2026, 11, 27),
            ),
            UnusedSource(
                "CFR Cyber Operations Tracker",
                "The licence allows no changed version",
                date(2026, 11, 24),
            ),
            UnusedSource(
                'ACLED, events tagged "suspected Russian activity"',
                "Needs the account of an institution",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "UCDP",
                "Counts deaths in armed conflicts, which are out of scope",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Maps of IISS, CSIS, GLOBSEC, PISM, AP and the Guardian",
                "Reports and graphics with no data file",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Wikipedia lists: [sabotage operations](https://en.wikipedia.org/wiki/Russian_sabotage_operations_in_Europe), [airspace violations](https://en.wikipedia.org/wiki/Violations_of_non-combatant_airspace_during_the_Russo-Ukrainian_war_(2022%E2%80%93present)), [assassination attempts](https://en.wikipedia.org/wiki/List_of_Russian_assassination_attempts_since_2022)",
                "ShareAlike terms do not fit the licences of the datasets",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Safeguard Defenders, Chinese overseas police stations",
                "PDF only, with ShareAlike terms",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Hackmageddon, and the conflict tracker of the CyberPeace Institute",
                "No download",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "Dyadic Cyber Incident Dataset", "Ends in 2020", date(2026, 11, 24)
            ),
            UnusedSource("ransomware.live", "Criminal groups only", date(2026, 11, 24)),
            UnusedSource(
                "GDELT",
                "Finds news, and the project collects no news",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "OpenSanctions", "Nothing in the project uses it", date(2026, 11, 24)
            ),
            UnusedSource(
                "Actor lists of ETDA and Malpedia",
                "ShareAlike terms do not fit the licences of the datasets",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "MITRE ATT&CK groups",
                "MISP galaxy already gives the threat groups",
                date(2026, 11, 24),
            ),
            UnusedSource(
                "World Bank, population",
                "The app shows no rate per million people",
                date(2026, 12, 11),
            ),
            UnusedSource(
                "Kaggle, datasets of incidents",
                "A site that hosts the datasets of others; only the one of DroneLedger fits",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "[DroneLedger](https://droneincidents.com/), drone incidents",
                "Not added yet; most of its incidents in Europe are also in EODI",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "MERICS, reports and trackers on China",
                "Reports with no table of incidents",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "CEIAS, trackers on China and Taiwan",
                "They record relations and opinions, not incidents",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "Sinopsis, articles on China",
                "Articles with no data file",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "Border guard of Poland, statistics",
                "Counts people, not incidents",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "Border guard of Lithuania, crossings from Belarus",
                "Counts people, not incidents, with no download",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "Border guard of Latvia, statistics",
                "Only links to yearly totals of Eurostat",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "Frontex, detections of illegal border crossings",
                "Monthly counts for each route, not incidents",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "FOI, study of people convicted of espionage in Europe",
                "PDF with totals and no list of cases",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "Leiden, Russia's Low-Level Agents in Europe",
                "Its rows are people, not incidents",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "RU-Europe Espionage, online spreadsheet",
                "Ends in 2022 and names no author",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "Northwestern University, submarine cable incidents: [Sentinel](https://aqualab.cs.northwestern.edu/sentinel-events), [CableIncidentsDB](https://github.com/ashkaranha/SubmarineCablesNU)",
                "No licence; no request sent",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "SubCableTrack, submarine cable incidents",
                "Two incidents in Europe since 2022, both already in the data",
                date(2026, 12, 28),
            ),
            UnusedSource(
                "SubcableIncidents, submarine cable incidents",
                "Three incidents in Europe since 2022, and no licence",
                date(2026, 12, 28),
            ),
        ),
    ),
)
"""The sections of the register after "In the data", in order."""


def docs_links(text: str) -> str:
    """Point each relative link of a text of the register to the same page of the docs site.

    Args:
        text: The Markdown text of `docs/sources.md`, whose links to another page of the
            docs are relative to `docs/`.
    """
    return re.sub(
        r"\]\(([\w/-]+)\.md(#[\w-]+)?\)",
        lambda link: f"]({DOCS_URL}{link[1]}.html{link[2] or ''})",
        text,
    )


def group_table(group: SourceGroup) -> pd.DataFrame:
    """The table of a group for the page: Markdown cells and column names in its language.

    A date has no-break spaces: else each date takes two lines, also on a wide screen,
    and the table is one half longer.

    Args:
        group: One of `SOURCE_GROUPS`.
    """
    return pd.DataFrame(
        [
            (
                docs_links(source.name),
                docs_links(source.reason),
                formats.day_month_year(source.checked).replace(" ", "\u00a0")
                if source.checked
                else gettext("not checked"),
            )
            for source in group.sources
        ],
        columns=[gettext("Source"), str(group.reason_label), str(CHECKED_LABEL)],
    )
