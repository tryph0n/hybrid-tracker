"""The limits of the method on the Data and method page: their links and their sources."""

import re

import pytest

from app.data_method_limits import limits
from tracker.sources import SOURCES


def test_each_limit_links_its_detail_on_the_page_or_in_the_docs():
    texts = limits(list(SOURCES))

    assert [text for text in texts if "](" not in text] == []
    assert set(re.findall(r"\(#([^)]+)\)", " ".join(texts))) == {
        "how-the-data-is-made",
        "places",
        "what-the-data-includes",
        "sources-that-are-not-used",
        "sources",
        "freshness-of-each-source",
    }


@pytest.mark.parametrize(("missing", "name"), [("eodi", "EODI"), ("leiden", "Leiden")])
def test_the_limit_on_the_match_rule_shows_only_when_both_of_its_sources_are_published(
    missing, name
):
    everything = limits(list(SOURCES))

    texts = limits([source for source in SOURCES if source != missing])

    assert len(texts) == len(everything) - 1
    assert [text for text in texts if name in text] == []
