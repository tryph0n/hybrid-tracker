"""The Data and method page: the sources, the definitions and the known limits."""

from collections.abc import Callable

import pandas as pd
import streamlit as st

from app import cache, data_limits, data_steps, page_credits
from app.blocks import (
    CREDITS_ICON,
    TEXT_WIDTH,
    chart_card,
    column_config,
    data_table,
)
from app.datasets import dataset_link
from app.source_records import records_section
from tracker.display import charts, formats
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import SOURCE_NAMES
from tracker.display.pages import (
    DATA_PATH,
    DATA_TITLE,
    ERROR_LABEL,
    INCLUSION_HEADING,
    PUBLISHED_DATASETS_HEADING,
)
from tracker.display.texts import approximate_help
from tracker.display.views import (
    DEFINITIONS_LABELS,
    FRESHNESS_LABELS,
    SOURCES_LABELS,
    coverage_bars,
    definitions_table,
    freshness_table,
    sources_table,
)
from tracker.schema import ORIGIN_NOTE
from tracker.sources import ERROR_FORM_URL, SOURCE_ALERTS_URL, SOURCES
from tracker.sources.base import ContextSource

URL_PATH = DATA_PATH
TITLE = DATA_TITLE
DESCRIPTION = lazy_gettext(
    "Where the data comes from, how fresh it is, and what is counted and what is not."
)

SECTIONS = {
    "sources": lazy_gettext("Sources"),
    "period-covered-by-each-source": lazy_gettext("Period covered by each source"),
    "what-each-source-records": lazy_gettext("What each source records"),
    "freshness-of-each-source": lazy_gettext("Freshness of each source"),
    "definitions": lazy_gettext("Definitions"),
    "what-the-data-includes": INCLUSION_HEADING,
    "how-the-data-is-made": lazy_gettext("How the data is made"),
    "known-limits": lazy_gettext("Known limits"),
    "report-an-error": ERROR_LABEL,
    "published-datasets": PUBLISHED_DATASETS_HEADING,
}
"""The sections of the page in page order: the fixed anchor and the heading of each.

The anchor is the slug of the English heading, so the French page has the same
addresses as the English one. Each heading call of the page and the list of
links read this table.
"""


def section_header(anchor: str) -> None:
    """Draw the heading of a section of the page with its fixed anchor."""
    st.header(str(SECTIONS[anchor]), anchor=anchor)


def section_link(anchor: str) -> str:
    """The Markdown link to a section of the page, with its heading as the text."""
    return f"[{SECTIONS[anchor]}](#{anchor})"


def sections_list() -> None:
    """Draw the list of links to the sections of the page."""
    st.markdown(
        "\n".join(f"- {section_link(anchor)}" for anchor in SECTIONS),
        width=TEXT_WIDTH,
    )


def render(loaded: cache.Loaded, page_of: Callable[[str], st.Page]) -> None:
    """Draw the title, the scope sentence, then each section of the page.

    Every figure of the page is about the whole published data and ignores the
    filters of the sidebar.

    Args:
        loaded: The published data, from `cache.load`.
        page_of: Gives the page of an address path, for the links to Credits and About.
    """
    st.title(gettext("Data and method"))
    st.caption(
        gettext(
            "Every figure on this page is about the whole published data and "
            "ignores the filters."
        ),
        width=TEXT_WIDTH,
    )
    sections_list()
    table = sources_table(
        loaded.events,
        loaded.quality,
        loaded.listed_sources,
        loaded.context,
        SOURCES,
        SOURCE_NAMES,
    )
    sources_section(table, loaded.listed_sources, page_of(page_credits.URL_PATH))
    coverage_section(table)
    section_header("what-each-source-records")
    records_section(loaded.events, table)
    freshness_section(loaded.quality, loaded.listed_sources)
    definitions_section()
    inclusion_section(loaded.listed_sources)
    section_header("how-the-data-is-made")
    data_steps.steps_section(loaded.listed_sources, section_link)
    limits_section(loaded.listed_sources)
    errors_section()
    datasets_section()


def sources_section(
    table: pd.DataFrame, listed_sources: list[str], credits_page: st.Page
) -> None:
    """Draw the Sources section: the table, the context notes and the Credits link.

    Args:
        table: The Sources table from `sources_table`.
        listed_sources: The sources of the table, context sources included.
        credits_page: The Credits page, which holds the citation of each source.
    """
    section_header("sources")
    data_table(
        table.drop(columns=["Key", "From", "To"]),
        alt=gettext("Sources, with their rows, dates and licence"),
        # A missing value shows as a blank cell, not "None", and Rows stays a
        # number column, so it sorts as numbers.
        placeholder="",
        hide_index=True,
        column_config=column_config(
            SOURCES_LABELS,
            {
                "Short name": lambda label: st.column_config.TextColumn(
                    label, pinned=True
                ),
                "Rows": lambda label: st.column_config.NumberColumn(
                    label,
                    format=formats.count_format(),
                    help=gettext(
                        "The rows of the source in the published data, whatever the "
                        "filters. One incident can have rows from several sources, "
                        "so the Incidents page, which counts incidents, shows other "
                        "numbers. Blank: the source holds no incidents (see the "
                        "note below)."
                    ),
                ),
                "Downloaded": lambda label: st.column_config.TextColumn(
                    label,
                    help=gettext("Time of the download whose data this table shows."),
                ),
                "Updated by source": lambda label: st.column_config.TextColumn(
                    label,
                    help=gettext(
                        "Date of the last change that the source gives. "
                        "Blank: the source gives no date. The To column gives the "
                        "newest date of its data."
                    ),
                ),
                "From text": lambda label: st.column_config.TextColumn(
                    label, help=approximate_help()
                ),
                "To text": lambda label: st.column_config.TextColumn(
                    label, help=approximate_help()
                ),
                "Link": lambda label: st.column_config.LinkColumn(label),
            },
        ),
    )
    context_notes = [
        gettext(
            "%(name)s holds %(holds)s, no incidents: its Rows cell is blank.",
            name=SOURCE_NAMES[name],
            holds=gettext(adapter.holds),
        )
        for name in listed_sources
        if isinstance(adapter := SOURCES[name].adapter, ContextSource)
    ]
    if context_notes:
        st.caption(" ".join(context_notes), width=TEXT_WIDTH)
    st.page_link(credits_page, label=str(page_credits.TITLE), icon=CREDITS_ICON)


def coverage_section(table: pd.DataFrame) -> None:
    """Draw the coverage chart, its caption and the note on the sources with no dates.

    Args:
        table: The Sources table from `sources_table`.
    """
    bars, undated = coverage_bars(table)
    with chart_card(
        str(SECTIONS["period-covered-by-each-source"]),
        level=2,
        anchor="period-covered-by-each-source",
    ):
        if not bars.empty:
            st.plotly_chart(
                cache.coverage_chart(bars),
                config=charts.chart_config(),
                alt=gettext(
                    "Bar chart of the period that each source covers, from its first "
                    "to its newest event day"
                ),
            )
        st.caption(
            gettext(
                "Each bar runs from the first to the newest event day of a source. "
                "A rise in counts can follow a new source and not a real change."
            ),
            width=TEXT_WIDTH,
        )
        if undated:
            st.caption(
                gettext(
                    "No bar for %(names)s: the source gives no dates that the page "
                    "can read.",
                    names=", ".join(undated),
                ),
                width=TEXT_WIDTH,
            )


def freshness_section(quality: pd.DataFrame | None, listed_sources: list[str]) -> None:
    """Draw the freshness table, or say that its figures are missing, then the link to the open source alerts.

    Args:
        quality: The quality table of the download, or None.
        listed_sources: The sources of the Sources table.
    """
    section_header("freshness-of-each-source")
    table = freshness_table(quality, listed_sources, SOURCE_NAMES)
    if table is None:
        st.info(gettext("The freshness figures are missing: no quality table."))
        alerts_link()
        return
    data_table(
        table,
        alt=gettext("Freshness of each source"),
        hide_index=True,
        column_config=column_config(
            FRESHNESS_LABELS,
            {
                "Short name": lambda label: st.column_config.TextColumn(
                    label, pinned=True
                ),
                **{
                    name: lambda label: st.column_config.NumberColumn(
                        label, format=formats.count_format()
                    )
                    for name in ("Rows", "Added", "Removed")
                },
            },
        ),
    )
    st.caption(
        gettext(
            "Figures of the newest run of the quality table. Added and Removed "
            "count the rows that this run added to and removed from the source."
        ),
        width=TEXT_WIDTH,
    )
    alerts_link()


def alerts_link() -> None:
    """Draw the link to the open issues of the source alerts."""
    st.link_button(
        gettext("Open source alerts"),
        SOURCE_ALERTS_URL,
        icon=":material/open_in_new:",
    )


def definitions_section() -> None:
    """Draw the table of the meaning of each domain, attribution and event status."""
    section_header("definitions")
    data_table(
        definitions_table(),
        alt=gettext("Definitions of each domain, attribution and event status"),
        hide_index=True,
        column_config=column_config(DEFINITIONS_LABELS),
    )


def inclusion_section(listed_sources: list[str]) -> None:
    """Draw the inclusion rule and the sentence on a state taken from a group.

    The paragraph on the sources that record the country of origin of a group
    names CEDB and EuRepoC, so it shows only when both have published rows.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    section_header("what-the-data-includes")
    st.markdown(
        gettext(
            "Every event of a category in scope that a source of the register "
            "records is in the data, whatever its attribution. Attribution `none` "
            "means that no state is named, or only suspicion, and then `actors` is "
            "empty. Terrorism and common crime with no state link stay out."
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext(
            "A state link is a statement by a source. The project never infers a "
            "state from the nationality or origin of a perpetrator. When a source "
            "records a state for an event, the event takes that state as the "
            "source gives it, and `attributed_by` says who gives it."
        ),
        width=TEXT_WIDTH,
    )
    if data_limits.all_listed(("cedb", "eurepoc"), listed_sources):
        st.markdown(
            gettext(
                "Some sources record as the state the country of origin of the group "
                "that they name: CEDB for the actor types `Hacktivist` and "
                "`Undetermined`, EuRepoC for the initiator categories "
                "`Non-state-group`, `Unknown` and `Other` and the subcategories "
                "`Hacktivist(s)`, `Ethnic actors` and `Religious actors`. The event "
                "takes that state too, and its `attributed_by` holds the words "
                '"%(note)s". Such a '
                "state is a statement of the source, not an inference of the "
                "project: the project reads it from a field of the source and does "
                "not derive it from the group.",
                note=ORIGIN_NOTE,
            ),
            width=TEXT_WIDTH,
        )


def limits_section(listed_sources: list[str]) -> None:
    """Draw the four known limits of the counts, then their measured counts.

    The limit on a CEDB row and the EuRepoC row of one incident shows once, here;
    its size is in the measured counts.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    section_header("known-limits")
    st.markdown(
        gettext("Counts are de-duplicated across sources only, not inside one source."),
        width=TEXT_WIDTH,
    )
    if data_limits.all_listed(("cedb", "eurepoc"), listed_sources):
        st.markdown(
            gettext("A CEDB row and the EuRepoC row of one incident count twice."),
            width=TEXT_WIDTH,
        )
    st.markdown(
        gettext(
            "Counts over time follow the coverage of each source, shown in the "
            "chart above."
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext(
            "Some dates are to the month or the year only: the event is dated the "
            "1st of the month that the source gives, or 1 January when the source "
            "gives the year only."
        ),
        width=TEXT_WIDTH,
    )
    data_limits.measured_section(listed_sources)


def errors_section() -> None:
    """Draw the link to the "Data error" form and where an error in a source goes."""
    section_header("report-an-error")
    st.markdown(
        gettext(
            "To report an error in the data, [open a Data error issue](%(url)s): "
            "the form asks for the fields that a fix needs.",
            url=ERROR_FORM_URL,
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext(
            "Report an error in the source data to that source. For a daily "
            "source, the next refresh brings the fix. A frozen snapshot changes "
            "only with a new version of the source."
        ),
        width=TEXT_WIDTH,
    )


def datasets_section() -> None:
    """Draw the two published datasets: the Hub link and the licence of each."""
    section_header("published-datasets")
    st.markdown(
        gettext("Open dataset: CC BY 4.0, on the Hub as {dataset}").format(
            dataset=dataset_link("open")
        ),
        width=TEXT_WIDTH,
    )
    st.markdown(
        gettext("NonCommercial dataset: CC BY-NC 4.0, on the Hub as {dataset}").format(
            dataset=dataset_link("nc")
        ),
        width=TEXT_WIDTH,
    )
