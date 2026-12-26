"""The table "What each source records" of the Data and method page."""

import pandas as pd
import streamlit as st

from app.blocks import TEXT_WIDTH, column_config
from tracker.display import formats
from tracker.display.i18n import gettext
from tracker.display.views import RECORDS_LABELS, records_table
from tracker.schema import DOMAINS


def records_section(events: pd.DataFrame, table: pd.DataFrame) -> None:
    """Draw the table of what each event source records, then its caption.

    The table holds every published row, whatever the filters.

    Args:
        events: The prepared events.
        table: The Sources table from `sources_table`.
    """
    st.dataframe(
        records_table(events, table),
        alt=gettext(
            "Table of what each event source records, with its period and its "
            "rows in each domain"
        ),
        # A domain with no row of a source shows a blank cell, not 0.
        placeholder="",
        hide_index=True,
        column_config=column_config(
            RECORDS_LABELS,
            {
                "Short name": lambda label: st.column_config.TextColumn(
                    label, pinned=True
                ),
                **{
                    domain: lambda label: st.column_config.NumberColumn(
                        label, format=formats.count_format()
                    )
                    for domain in DOMAINS
                },
            },
        ),
    )
    st.caption(
        gettext(
            "A cell counts the rows of the source in the domain. An incident with "
            "rows of two sources counts in the cell of each. Blank: the source "
            "holds no row in the domain."
        ),
        width=TEXT_WIDTH,
    )
