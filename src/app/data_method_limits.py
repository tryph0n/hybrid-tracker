"""The limits of the method, in the section "Known limits" of the Data and method page.

They stand between the limits of the counts, which `page_data` draws, and the
measured counts of `data_limits`. Each one says what the limit changes for the
reader and links its detail. It repeats no text of another section of the page.
"""

import streamlit as st

from app.blocks import TEXT_WIDTH
from app.data_sections import MATCH_RECORD_URL, Item, section_link, shown
from tracker.display.i18n import lazy_gettext
from tracker.display.labels import PERIOD_LABELS
from tracker.sources import DOCS_URL


def limits(listed_sources: list[str]) -> list[str]:
    """The paragraph of each limit, in the order of the page.

    Args:
        listed_sources: The sources of the Sources table, context sources
            included. The limit on the pairs that set the match rule shows only
            when both of their sources are in it.
    """
    # Built at each call: the links hold headings in the language of the session.
    items = [
        Item(
            ("eodi", "leiden"),
            lazy_gettext(
                "The match rule and its corrections by hand were set on the same "
                "pairs that [measure them](%(measures)s), so the real result can be "
                "lower than these measures. The pairs come from EODI and Leiden rows "
                'of one period: the step "Build" of %(made)s explains the rule and '
                "gives their number.",
                measures=MATCH_RECORD_URL + "#measures-and-targets",
                made=section_link("how-the-data-is-made"),
            ),
        ),
        Item(
            (),
            lazy_gettext(
                "When the sources of an incident give it different domains, it counts "
                "once in each, so the [counts by domain](%(url)s) can add up to more "
                "than the number of incidents.",
                url=DOCS_URL + "data-dictionary.html#cluster-columns",
            ),
        ),
        Item(
            (),
            lazy_gettext(
                'A period other than "%(all_time)s" can [leave out an event](%(url)s) '
                "dated to the month or the year only, even when it took place inside "
                "that period.",
                all_time=PERIOD_LABELS["all"],
                url=DOCS_URL + "data-dictionary.html#known-limits",
            ),
        ),
        Item(
            (),
            lazy_gettext(
                "When a source places an event in a town and gives no coordinates, the "
                "data takes those of the town, which are approximate, if the GeoNames "
                "list that the project uses has a town of that name in the country. "
                "When towns of one country share the name, a fixed order picks one, and "
                "it can be the wrong one. An event that the source places only in a "
                "country, a region or a sea gets no coordinates: see %(places)s.",
                places=section_link("places"),
            ),
        ),
        Item(
            (),
            lazy_gettext(
                "The rule of %(inclusion)s says which events can be in the data, and "
                "when a state is shown.",
                inclusion=section_link("what-the-data-includes"),
            ),
        ),
        Item(
            (),
            lazy_gettext(
                "An incident that only an unused source records is missing from the "
                'data: see %(unused)s, and the step "Choice of sources" of %(made)s '
                "for the rule that chooses the sources.",
                unused=section_link("sources-that-are-not-used"),
                made=section_link("how-the-data-is-made"),
            ),
        ),
        Item(
            (),
            lazy_gettext(
                "The data shown for a source can be older than the source: between two "
                "refreshes, or after a failed one, which keeps the last good data. "
                "%(sources)s gives the time of the download that the data comes from, "
                "and %(freshness)s the time of the last fetch that worked.",
                sources=section_link("sources"),
                freshness=section_link("freshness-of-each-source"),
            ),
        ),
        Item(
            (),
            lazy_gettext(
                "When the app cannot read the published data on Hugging Face, it shows "
                "the data of its last successful read or, if it had none since it "
                "started, the [events stored with the app](%(url)s) when it was built. "
                "That data can be older, and the footer then says so.",
                url=DOCS_URL + "app.html#dashboard-data",
            ),
        ),
    ]
    return shown(items, listed_sources)


def limits_part(listed_sources: list[str]) -> None:
    """Draw each limit as a paragraph, like the limits of the counts above them.

    Args:
        listed_sources: The sources of the Sources table, context sources included.
    """
    for text in limits(listed_sources):
        st.markdown(text, width=TEXT_WIDTH)
