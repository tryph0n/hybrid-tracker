"""The two tables that compare the sources, above the sections of "Each source"."""

from collections.abc import Mapping, Sequence
from typing import Any, cast

import pandas as pd
import streamlit as st

from app.blocks import TEXT_WIDTH, column_config, data_table, small
from app.data_sections import section_link
from tracker.display import formats
from tracker.display.i18n import LazyString, gettext, lazy_gettext
from tracker.display.labels import (
    ATTRIBUTION_HEADERS,
    ATTRIBUTION_LABELS,
    DATE_PRECISION_LABELS,
)
from tracker.display.views import source_shares
from tracker.schema import ATTRIBUTIONS, DATE_PRECISIONS


def share_text(fraction: float) -> str:
    """Write a share, with no decimal when it is exactly 0 or 1.

    So "0%" says that no event has the value, and "0.0%" that a few have it.

    Args:
        fraction: The share as a fraction of one.
    """
    if fraction in (0, 1):
        return formats.percent_text(str(int(fraction * 100)))
    return formats.share(fraction)


def shares_table(
    events: pd.DataFrame,
    listed_sources: list[str],
    column: str,
    values: Sequence[str],
    labels: Mapping[str, LazyString],
    *,
    alt: str,
    helps: Mapping[str, LazyString] | None = None,
) -> None:
    """Draw the share of the events of each source at each value of a field.

    A cell stays a number, so a click on a header sorts it as a number, and a
    `Styler` writes its text: a column format cannot write the decimal mark of
    French.

    Args:
        events: The prepared events.
        listed_sources: The sources of the Sources table, context sources included.
        column: The field, a column of `events` with one value in each row.
        values: The values of the field, in the order of the columns.
        labels: The header of each value.
        alt: The accessible name of the table.
        helps: The help of the header of each value, or None for no help.
    """
    shares = source_shares(events, listed_sources, column, values)
    data_table(
        shares.style.format(cast(Any, share_text), subset=list(values)),
        alt=alt,
        hide_index=True,
        column_config=column_config(
            {
                "Short name": lazy_gettext("Short name"),
                **{value: labels[value] for value in values},
            },
            {
                "Short name": lambda label: st.column_config.TextColumn(
                    label, pinned=True
                ),
                **{
                    value: lambda label, text=text: st.column_config.NumberColumn(
                        label, help=str(text)
                    )
                    for value, text in (helps or {}).items()
                },
            },
        ),
    )


def comparison_tables(events: pd.DataFrame, listed_sources: list[str]) -> None:
    """Draw the shares by date precision and by attribution, each under its heading.

    Two tables and not one: they answer two questions, and one table of eight
    shares does not fit a phone. The notes are small text and not captions,
    because one of them holds a link.

    Args:
        events: The prepared events.
        listed_sources: The sources of the Sources table, context sources included.
    """
    st.subheader(
        gettext("Share of events by date precision"), anchor="share-by-date-precision"
    )
    shares_table(
        events,
        listed_sources,
        "date_precision",
        DATE_PRECISIONS,
        DATE_PRECISION_LABELS,
        alt=gettext("Share of the events of each source at each date precision"),
    )
    st.markdown(
        small(
            gettext(
                "Each row adds up to 100%% of the events of the source in the published "
                'data. With "%(approximate)s", the source gives a day and marks it as '
                'approximate. With "%(month)s" or "%(year)s", the day is unknown. A '
                "source that never marks a day as approximate has no event under "
                '"%(approximate)s", so its events under "%(day)s" can include days '
                "that it is unsure of.",
                **{value: str(label) for value, label in DATE_PRECISION_LABELS.items()},
            )
        ),
        width=TEXT_WIDTH,
    )
    st.subheader(
        gettext("Share of events by attribution"), anchor="share-by-attribution"
    )
    shares_table(
        events,
        listed_sources,
        "attribution",
        ATTRIBUTIONS,
        ATTRIBUTION_HEADERS,
        alt=gettext("Share of the events of each source at each attribution"),
        helps=ATTRIBUTION_LABELS,
    )
    st.markdown(
        small(
            gettext(
                "Each row adds up to 100%% of the events of the source in the published "
                "data. %(definitions)s says what each attribution means. A share does "
                "not say how sure an attribution is. A source that lists only incidents "
                'linked to a state has no event under "%(none)s", so its shares do not '
                "compare with those of a source that also lists the others.",
                definitions=section_link("definitions"),
                none=ATTRIBUTION_HEADERS["none"],
            )
        ),
        width=TEXT_WIDTH,
    )
