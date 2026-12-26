"""The numbers and dates of the text come from the format module, in each language."""

import ast
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from test_views import left_out_of

from app.overview import last_30_tile
from tracker.display.texts import (
    count_title,
    figure_values,
    left_out_note,
    selection_size,
    stop_text,
)
from tracker.display.views import SourceStop

SRC = Path(__file__).resolve().parents[1] / "src"
SCANNED = [SRC / "app", SRC / "tracker" / "display"]
FORMAT_MODULE = SRC / "tracker" / "display" / "formats.py"
NNBSP = "\u202f"


def english_format_specs(source: str) -> list[str]:
    """Lists the format specs of f-strings and `format` calls with a `,` or a `%`."""
    specs = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            specs.append(
                "".join(
                    part.value
                    for part in ast.walk(node.format_spec)
                    if isinstance(part, ast.Constant)
                )
            )
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "format"
            and isinstance(node.func.value, ast.Constant)
            and isinstance(node.func.value.value, str)
        ):
            specs += [
                part.split("}", 1)[0].split(":", 1)[1]
                for part in node.func.value.value.split("{")[1:]
                if ":" in part.split("}", 1)[0]
            ]
    return [spec for spec in specs if "," in spec or "%" in spec]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param('f"{n:,}"', [","], id="count"),
        pytest.param('f"{share:.1%}"', [".1%"], id="share"),
        pytest.param('f"{day:%B}"', ["%B"], id="month-name"),
        pytest.param('"{n:,}".format(n=n)', [","], id="format-call"),
        pytest.param('f"{n:.2f} {x:>5} {s!r}"', [], id="other-specs-pass"),
        pytest.param('"%{customdata:,}"', [], id="plain-string-passes"),
    ],
)
def test_the_source_test_finds_an_english_format_spec(source, expected):
    assert english_format_specs(source) == expected


def test_no_module_of_the_app_or_the_display_writes_a_number_or_a_date_with_a_format_spec():
    found = {
        str(path.relative_to(SRC)): specs
        for folder in SCANNED
        for path in sorted(folder.rglob("*.py"))
        if path != FORMAT_MODULE
        and (specs := english_format_specs(path.read_text(encoding="utf-8")))
    }
    assert found == {}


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
            f"(2022\u00a0: 1{NNBSP}234). They still count in the totals.",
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
    stop_of = SourceStop("leiden", pd.Timestamp("2025-03-03"), "day", True, "Frozen.")

    assert count_title(1234, "located") == heading
    assert left_out_note(left_out, False) == note
    assert stop_text(stop_of, "Leiden").startswith(stop)


@pytest.mark.parametrize(
    ("lang", "last", "previous", "change"),
    [
        pytest.param("en", 1234, 0, "1,234", id="en-rise"),
        pytest.param("fr", 1234, 0, f"1{NNBSP}234", id="fr-rise"),
        pytest.param("en", 3, 1005, "-1,002", id="fall-starts-with-hyphen"),
        pytest.param("en", 7, 7, "0", id="no-change-is-zero"),
    ],
)
def test_the_last_30_days_change_is_written_in_the_page_language(
    marked_french_catalogue, language, lang, last, previous, change
):
    language(lang)
    shown = SimpleNamespace(
        last_30=last, previous_30=previous, no_delay_sources=[], delayed_names=[]
    )

    assert last_30_tile(shown, "5", "help", None).change == change


@pytest.mark.parametrize(
    ("lang", "value"),
    [
        pytest.param("en", "1,234", id="en"),
        pytest.param("fr", f"1{NNBSP}234", id="fr"),
    ],
)
def test_the_headline_figures_are_written_in_the_page_language(
    marked_french_catalogue, language, lang, value
):
    language(lang)
    shown = SimpleNamespace(
        lines=[0, 0], by_country=[0] * 1234, last_30=1234, official_count=1
    )

    figures = figure_values(shown)

    assert (figures["Countries"], figures["Last 30 days"]) == (value, value)


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        pytest.param(0, "0 incident dans la sélection.", id="zero-is-singular"),
        pytest.param(1, "1 incident dans la sélection.", id="one-is-singular"),
        pytest.param(2, "2 incidents dans la sélection.", id="two-is-plural"),
        pytest.param(
            1_000_000,
            f"1{NNBSP}000{NNBSP}000 d'incidents dans la sélection.",
            id="millions-take-the-de-form",
        ),
        pytest.param(
            2_500_000,
            f"2{NNBSP}500{NNBSP}000 incidents dans la sélection.",
            id="not-a-whole-million-is-plural",
        ),
    ],
)
def test_a_plural_message_takes_the_form_of_the_french_rule_of_the_real_catalogue(
    real_french_catalogue, language, count, expected
):
    language("fr")

    assert selection_size(count) == expected
