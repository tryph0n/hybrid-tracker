"""The section "How the data is made" of the Data and method page.

It holds one short paragraph for each step of the data run, with a link to the
detail. A number that the run uses comes from `tracker.method`, so the page
states the value that the run applies.
"""

import streamlit as st

from app.blocks import TEXT_WIDTH
from app.data_sections import Item, section_link, shown
from tracker.display import formats
from tracker.display.i18n import gettext, lazy_gettext
from tracker.method import DISTANCE_KM, MAX_FETCH_AGE_DAYS, MAX_SHRINK
from tracker.sources import DOCS_URL

EODI_LEIDEN_PAIRS = 130
"""Number of pairs in `tests/fixtures/dedup_pairs.csv`. The image of the app
holds no test file, so the size is written here and a test compares it with the
file."""

EUREPOC_CEDB_PAIRS = 20
"""Number of pairs in `tests/fixtures/dedup_pairs_cedb.csv`, compared with the
file by the same test."""

STORES_URL = DOCS_URL + "high-level-design.html#stores-and-published-datasets"
MATCH_RECORD_URL = DOCS_URL + "decisions/0004-deduplication.html"


def build_step(listed_sources: list[str]) -> str:
    """The paragraph of the build, with each labelled sample of the match rule.

    Args:
        listed_sources: The sources of the Sources table. The sentence on a
            sample shows only when both of its sources are in it.
    """
    # Built at each call: the numbers are written in the language of the session.
    items = [
        Item(
            (),
            lazy_gettext(
                "**Build.** The tables of the event sources are joined in one, without "
                "the sources that have no table yet. A source that holds no incidents "
                "keeps a table of its own. A row that names a place in one country and "
                "has no coordinates gets the [coordinates of the town](%(columns)s) of "
                "that name in GeoNames, when the country has one. Rows of different "
                "sources that match form one cluster, which holds at most one row of "
                "each source and counts as one incident. The [match rule](%(rule)s) "
                "asks for a shared country and for dates that overlap or are one day "
                "apart, where a date known to the month or the year covers all of it. "
                "It also asks for less than %(distance)s km between the two rows, or "
                "for similar titles, one of which names the place of the other row. "
                "Some pairs are corrected by hand.",
                columns=DOCS_URL + "data-dictionary.html#columns",
                rule=MATCH_RECORD_URL + "#in-short",
                distance=formats.decimal_text(f"{DISTANCE_KM:g}"),
            ),
        ),
        Item(
            ("eodi", "leiden"),
            lazy_gettext(
                "The rule is measured on [%(count)s pairs](%(url)s) of EODI and "
                "Leiden rows that were labelled by hand.",
                count=formats.number(EODI_LEIDEN_PAIRS),
                url=MATCH_RECORD_URL + "#labelled-sample",
            ),
        ),
        Item(
            ("eurepoc", "cedb"),
            lazy_gettext(
                "The rule cannot match a EuRepoC row with a CEDB row: a separate "
                "sample of [%(count)s pairs](%(url)s) shows it.",
                count=formats.number(EUREPOC_CEDB_PAIRS),
                url=MATCH_RECORD_URL + "#labelled-sample-of-the-cyber-events-database",
            ),
        ),
    ]
    return " ".join(shown(items, listed_sources))


def steps(listed_sources: list[str]) -> list[str]:
    """The paragraph of each step of the data run, in the order of the run.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    return [
        gettext(
            "**Choice of sources.** A source enters the data only when its licence, "
            "or a written permission, lets the project publish it again. The "
            "[source register](%(url)s) gives the licence of each source and lists "
            "the sources that are not in the data.",
            url=DOCS_URL + "sources.html",
        ),
        gettext(
            "**Download.** The files of each source are kept unchanged in a "
            "[private store](%(url)s), because they hold content that the project "
            "does not publish again.",
            url=STORES_URL,
        ),
        gettext(
            "**Mapping and checks.** An [adapter for each source](%(url)s) maps its "
            "files to the columns of the data, and the events follow the rule of the "
            "section %(inclusion)s. The refresh of a source stops on a label that the "
            "adapter does not know or on a row that fails the checks. The refresh of "
            "an event source also stops on a loss of more than %(share)s of its "
            "stored events. The source then keeps its last good table, and the other "
            "sources go on.",
            url=DOCS_URL + "add-a-source.html#how-a-source-runs",
            inclusion=section_link("what-the-data-includes"),
            share=formats.share(MAX_SHRINK),
        ),
        build_step(listed_sources),
        gettext(
            "**Quality.** Each run writes one row for each source in the quality "
            "table, and the section %(freshness)s shows the newest one. A source "
            "with a problem, for example no successful daily download for more than "
            "%(days)s days, does not stop the run: [an alert issue](%(url)s) opens "
            "or is updated. A failed run opens its own issue, and a monitor sends "
            "an alert when no daily run succeeds.",
            freshness=section_link("freshness-of-each-source"),
            days=formats.number(MAX_FETCH_AGE_DAYS),
            url=DOCS_URL + "operations.html#alerts",
        ),
        gettext(
            "**Publish.** The open dataset leaves out the rows of the NonCommercial "
            "sources, and the NonCommercial dataset holds the rows of every source: "
            "see the section %(datasets)s and [how to load them](%(load)s). Each "
            "file is read back after it is sent and compared byte for byte. A "
            "[version tag](%(stores)s) never moves.",
            datasets=section_link("published-datasets"),
            load=DOCS_URL + "load-the-data.html",
            stores=STORES_URL,
        ),
        gettext(
            "**Schedule.** [The run](%(url)s) starts every day, and the app then "
            "reads the new data.",
            url=DOCS_URL + "high-level-design.html#runs",
        ),
    ]


def steps_section(listed_sources: list[str]) -> None:
    """Draw the steps as a numbered list, then the links to the whole picture.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    st.markdown(
        "\n".join(
            f"{number}. {text}" for number, text in enumerate(steps(listed_sources), 1)
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext(
            "The [high-level design](%(design)s) shows the path of the data in a "
            "diagram, and the [case study](%(study)s) gives the choices behind it "
            "and what they cost.",
            design=DOCS_URL + "high-level-design.html",
            study=DOCS_URL + "case-study.html",
        ),
        width=TEXT_WIDTH,
    )
