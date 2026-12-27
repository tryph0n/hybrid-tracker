"""The limits of the method on the Data and method page: their links."""

import re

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
