"""The numbers and dates of the text come from the format module, in each language."""

import pandas as pd
import pytest
from test_views import left_out_of

from tracker.display.texts import count_title, left_out_note, stop_text
from tracker.display.views import SourceStop

NNBSP = "\u202f"


@pytest.mark.parametrize(
    ("lang", "heading", "note", "stop"),
    [
        pytest.param(
            "en",
            "1,234 incidents at a place",
            "1,234 incidents of this selection are left out of the bars, "
            "because the date is known to the year only and the bars are monthly "
            "(2022: 1,234). They still count in the totals.",
            "Leiden covers events up to 3 March 2025.",
            id="en",
        ),
        pytest.param(
            "fr",
            f"[fr] 1{NNBSP}234 incidents at a place",
            f"[fr] 1{NNBSP}234 incidents of this selection are left out of the bars, "
            "because the date is known to the year only and the bars are monthly "
            f"(2022: 1{NNBSP}234). They still count in the totals.",
            "[fr] Leiden covers events up to 3 mars 2025.",
            id="fr",
        ),
    ],
)
def test_the_counts_and_the_stop_date_of_a_text_take_the_marks_of_the_page_language(
    marked_french_catalogue, language, lang, heading, note, stop
):
    language(lang)
    left_out = left_out_of(["2022-01-01"] * 1234, ["year"] * 1234, False)
    stop_of = SourceStop("leiden", pd.Timestamp("2025-03-03"), "day", True)

    assert count_title(1234, "located") == heading
    assert left_out_note(left_out, False) == note
    assert stop_text(stop_of, "Leiden", "Frozen.").startswith(stop)
