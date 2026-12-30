"""The measured counts of the Data and method page, under the known limits.

The counts are a snapshot of `MEASURE_DATE`, except those that give a date of their
own because they were not measured again. They come from a check that read the
rows that the sources served, not only the published rows, so the app cannot
count them and they do not follow the filters or the daily refresh. A change of a
filter or of the de-duplication updates its line here.
"""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from app.blocks import TEXT_WIDTH
from app.data_sections import MATCH_RECORD_URL, Item, all_listed, shown
from tracker.display import formats
from tracker.display.i18n import LazyString, gettext, lazy_gettext
from tracker.display.labels import SOURCE_NAMES
from tracker.schema import EUROPEAN_STATES

MEASURE_DATE = lazy_gettext("30 December 2026")
EUVSDISINFO_CHECK_DATE = lazy_gettext("14 December 2026")
"""The day of the comparison with the server of the source, which needs its key."""
LEIDEN_WORKBOOK_DATE = lazy_gettext("14 December 2026")
"""The day of the last count of the rows in the Leiden workbook that are not published."""


@dataclass(frozen=True)
class Step:
    """One row of the filters table."""

    source: str
    step: LazyString
    rows_left: int


@dataclass(frozen=True)
class SourcePart:
    """A measured count of one source, under a title of its own."""

    source: str
    title: LazyString
    text: LazyString


STEPS = [
    Step("cedb", lazy_gettext("Rows that the source serves"), 18393),
    Step(
        "cedb",
        lazy_gettext(
            "A target country, the European Union, or a place that a person read in "
            "the text of the source"
        ),
        17681,
    ),
    Step(
        "cedb",
        lazy_gettext(
            "Target on the European list of %(count)d states, in Greenland, "
            "Gibraltar, the Isle of Man or Guernsey, the European Union, or a place "
            "that a person read",
            count=len(EUROPEAN_STATES),
        ),
        3761,
    ),
    Step("cedb", lazy_gettext("Start on or after 1 January 2022"), 2194),
    Step(
        "cedb",
        lazy_gettext("Actor type not Criminal, Terrorist or Hobbyist: published"),
        904,
    ),
    Step("eurepoc", lazy_gettext("Incidents that the source serves"), 3414),
    Step(
        "eurepoc",
        lazy_gettext("A start date, or an end date that replaces it"),
        3329,
    ),
    Step(
        "eurepoc",
        lazy_gettext(
            "Start on or after 1 January 2022, or one of the 5 incidents that a "
            "person kept by hand"
        ),
        1789,
    ),
    Step(
        "eurepoc",
        lazy_gettext(
            "A receiver on the European list, a European region code, or a place "
            "that a person read in the text of the source"
        ),
        576,
    ),
    Step(
        "eurepoc",
        lazy_gettext(
            "At least one initiator that is not a criminal, a terrorist, an "
            "individual hacker or a hacker for hire with no state link, or no "
            "initiator: published"
        ),
        469,
    ),
    Step("eodi", lazy_gettext("Rows that the source serves, all published"), 461),
    Step(
        "leiden",
        lazy_gettext(
            "Rows of the EventData sheet, on %(date)s", date=LEIDEN_WORKBOOK_DATE
        ),
        169,
    ),
    Step("leiden", lazy_gettext("Rows with an incident year: published"), 146),
]

FILTERS_NOTE = lazy_gettext(
    "The steps are in the order in which the tracker applies them, so a row that "
    "fails two filters counts at the first one."
)

LEIDEN_ROWS = Item(
    ("leiden",),
    lazy_gettext(
        "The Leiden workbook was last read for this part on %(date)s: the 23 rows "
        "left out are 19 blank rows and 4 notes of the author.",
        date=LEIDEN_WORKBOOK_DATE,
    ),
)

FILTERS_TOTAL = Item(
    ("cedb", "eurepoc", "eodi", "leiden"),
    lazy_gettext(
        "The four published counts add up to the 1,980 rows of the NonCommercial "
        "dataset, which form 1,867 incidents."
    ),
)

ROW_ITEMS = [
    Item(
        ("cedb",),
        lazy_gettext(
            "CEDB can record one wave of attacks as several rows, one for each "
            "affected organisation: 12 CEDB rows record the NoName057(16) DDoS "
            "attacks of 11 January 2025 on Italian institutional and company "
            "sites. 192 CEDB rows share their title with another CEDB row (53 titles)."
        ),
    ),
    Item(
        ("eurepoc",),
        lazy_gettext(
            "EuRepoC records one row for each incident or campaign. No two "
            "EuRepoC rows have the same title."
        ),
    ),
    Item(
        ("leiden",),
        lazy_gettext(
            "Leiden can record one long activity as one row for each period: 24 "
            "Leiden rows share their title with another Leiden row (10 titles), "
            "for example Operation Doppelganger (4 rows, May 2022 to January "
            "2025)."
        ),
    ),
    Item(
        ("eodi",),
        lazy_gettext(
            "EODI: 8 rows share their title with another EODI row (4 titles)."
        ),
    ),
]

ROWS_CLOSING = lazy_gettext(
    "No rule of the tracker joins two rows of one source ([decision record 0004, "
    "Duplicates in one source](%(url)s)). So each of these rows counts as one "
    "incident, unless a person joined it with another row.",
    url=MATCH_RECORD_URL + "#duplicates-in-one-source",
)

TWICE_SOURCES = ("eodi", "leiden", "eurepoc", "cedb")

TWICE_ITEMS = [
    Item(
        TWICE_SOURCES,
        lazy_gettext(
            "The match rule, with some corrections by hand, joins rows of EODI and "
            "Leiden only: 11 incidents."
        ),
    ),
    Item(
        TWICE_SOURCES,
        lazy_gettext(
            "A pair can match only when both rows have coordinates, or when the "
            "title of one row names the place of the other, give or take a few "
            "letters, and this place is finer than the country."
        ),
    ),
    Item(
        TWICE_SOURCES,
        lazy_gettext(
            "Only EODI rows have coordinates or a place below the country, so the "
            "rule can join a EuRepoC, CEDB or Leiden row only with an EODI row "
            "([decision record 0004, Match rule](%(url)s)).",
            url=MATCH_RECORD_URL + "#match-rule",
        ),
    ),
    Item(
        TWICE_SOURCES,
        lazy_gettext(
            "A person compared the cyber rows of the data of %(date)s and joined the "
            "ones that record one incident: 197 rows, which make 95 incidents. "
            "Without these joins, the same data gives 1,969 incidents, not 1,867.",
            date=MEASURE_DATE,
        ),
    ),
    Item(
        TWICE_SOURCES,
        lazy_gettext(
            "What can still count twice: 9 incidents, at most, are a whole wave of "
            "attacks and count beside the incidents of their targets. 6 pairs of rows "
            "stay apart, because the sources do not settle if they record one "
            "incident."
        ),
    ),
    Item(
        TWICE_SOURCES,
        lazy_gettext(
            "19 of the 426 CEDB rows of 2025 and 2026 repeat an incident that another "
            "row records. So 2 or 3 new CEDB rows can count twice every three months, "
            "until a person joins them."
        ),
    ),
]

CODING_ITEMS = [
    Item(
        ("cedb",),
        lazy_gettext(
            "By the coding of the source: of the CEDB rows of 2022 or later with "
            "a European target, CEDB codes 1,279 `Criminal` and 11 `Hobbyist`. "
            "The tracker leaves them out as common crime, because it takes the "
            "actor type that the source records. 25 of the `Criminal` rows give the motive Protest (13), "
            "Political-Espionage (8) or Sabotage (4)."
        ),
    ),
]

FILTER_ITEMS = [
    Item(
        ("eurepoc",),
        lazy_gettext(
            "21 EuRepoC incidents with a European receiver and an initiator that the "
            "filters keep, and with no start date and no end date: the tracker "
            "cannot place them in time."
        ),
    ),
]

LEFT_OUT_TOTAL = Item(
    ("cedb", "eurepoc"),
    lazy_gettext(
        "In all, 46 rows of CEDB and EuRepoC (25 + 21 = 46), against 1,373 "
        "published rows of these two sources."
    ),
)

SOURCE_PARTS = [
    SourcePart(
        "leiden",
        lazy_gettext("Leiden `Excluded` sheet"),
        lazy_gettext(
            "On %(date)s, the Leiden workbook listed in a separate sheet 78 "
            "incidents of 2022 to 2025 that its author leaves out of the dataset; "
            "the reasons that the sheet gives include no clear link with Russia. "
            "The tracker takes the rows of the dataset only, because the inclusion "
            "rule takes the events that a source records, and the author does not "
            "record these as events of the dataset.",
            date=LEIDEN_WORKBOOK_DATE,
        ),
    ),
    SourcePart(
        "stanford",
        lazy_gettext("Stanford days with no row"),
        lazy_gettext(
            "The GNSS interference table has no row for 6 days: 8 and 10 October "
            "2022, 31 October 2024, 24 December 2025, 17 February 2026 and 9 May "
            "2026. On 31 October 2024, every row of the file that the source "
            "served has 0 aircraft. A day with no row has no measure; it does "
            "not show that no interference took place."
        ),
    ),
    SourcePart(
        "euvsdisinfo",
        lazy_gettext("EUvsDisinfo cases per month"),
        lazy_gettext(
            "The cases per month in the tracker: 77 to 199 from January 2022 to "
            "May 2024, 29 in June 2024, 127 to 207 from July 2024 to July 2025, "
            "10 to 57 from August 2025 to November 2026. From May 2025 to "
            "November 2026, each count per month equals the count that the "
            "EUvsDisinfo server gives with its date filter, and the 6,500 cases "
            "from January 2022 equal its total from that date (checked on "
            "%(date)s). The part gives no cause for the change of August 2025, "
            "because no source states one.",
            date=EUVSDISINFO_CHECK_DATE,
        ),
    ),
]


def steps_table(listed_sources: list[str]) -> pd.DataFrame:
    """Return the filters table, with the rows of the published sources only.

    Args:
        listed_sources: The sources of the Sources table.

    Returns:
        A table with the columns Short name, Step and Rows left.
    """
    return pd.DataFrame(
        [
            {
                "Short name": SOURCE_NAMES[step.source],
                "Step": str(step.step),
                "Rows left": step.rows_left,
            }
            for step in STEPS
            if all_listed((step.source,), listed_sources)
        ],
        columns=["Short name", "Step", "Rows left"],
    )


def source_parts(listed_sources: list[str]) -> list[tuple[str, str]]:
    """The title and the text of each measured count of one source.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    return [
        (str(part.title), str(part.text))
        for part in SOURCE_PARTS
        if all_listed((part.source,), listed_sources)
    ]


def heading(title: str) -> None:
    """Draw the title of one part."""
    st.markdown(f"**{title}**", width=TEXT_WIDTH)


def draw_steps(table: pd.DataFrame) -> None:
    """Draw the filters table with `st.table`, which wraps a long step.

    `st.dataframe` cuts it, and a phone cannot show the rest of the text.

    Args:
        table: The table of `steps_table`.
    """
    st.table(
        table.assign(**{"Rows left": table["Rows left"].map(formats.number)}).rename(
            columns={
                "Short name": gettext("Short name"),
                "Step": gettext("Step"),
                "Rows left": gettext("Rows left"),
            }
        ),
        alt=gettext("Filters of the event sources, with the rows left after each step"),
        hide_index=True,
    )


def measured_section(listed_sources: list[str]) -> None:
    """Draw the measured counts in one expander under the known limits.

    Args:
        listed_sources: The sources of the Sources table, context sources
            included. A table row, part or sentence that names a source shows
            only when that source has published rows.
    """
    table = steps_table(listed_sources)
    rows = shown(ROW_ITEMS, listed_sources)
    twice = shown(TWICE_ITEMS, listed_sources)
    with st.expander(gettext("Measured counts, %(date)s", date=MEASURE_DATE)):
        st.markdown(
            gettext(
                "The counts of this part are fixed values measured on %(date)s, "
                "except where a text gives another date. "
                "The rows that the filters leave out are not in the published "
                "data, so the app cannot count them. This part is an exception "
                "to the rule of the page that every figure is about the whole "
                "published data: its counts also cover the rows that the sources "
                "served and that the filters leave out. They do not follow the "
                "filters of the app.",
                date=MEASURE_DATE,
            ),
            width=TEXT_WIDTH,
        )
        if not table.empty:
            heading(gettext("Filters of the event sources"))
            draw_steps(table)
            st.markdown(str(FILTERS_NOTE), width=TEXT_WIDTH)
            for text in shown([LEIDEN_ROWS, FILTERS_TOTAL], listed_sources):
                st.markdown(text, width=TEXT_WIDTH)
        if rows:
            heading(gettext("What one row is in each source"))
            st.markdown("\n".join(f"- {text}" for text in rows), width=TEXT_WIDTH)
            st.markdown(str(ROWS_CLOSING), width=TEXT_WIDTH)
        if twice:
            heading(gettext("One incident in several rows"))
            for text in twice:
                st.markdown(text, width=TEXT_WIDTH)
        left_out_part(listed_sources)
        for title, text in source_parts(listed_sources):
            heading(title)
            st.markdown(text, width=TEXT_WIDTH)


def left_out_part(listed_sources: list[str]) -> None:
    """Draw the rows that the filters leave out and that the inclusion rule can take.

    Args:
        listed_sources: The sources of the Sources table.
    """
    coding = shown(CODING_ITEMS, listed_sources)
    by_filter = shown(FILTER_ITEMS, listed_sources)
    if not coding and not by_filter:
        return
    heading(
        gettext("Rows that the filters leave out and that the inclusion rule can take")
    )
    lines = [f"- {text}" for text in coding]
    if by_filter:
        lines.append(f"- {gettext('By a filter of the tracker:')}")
        lines.extend(f"  - {text}" for text in by_filter)
    st.markdown("\n".join(lines), width=TEXT_WIDTH)
    for text in shown([LEFT_OUT_TOTAL], listed_sources):
        st.markdown(text, width=TEXT_WIDTH)
