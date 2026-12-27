"""The sources that the project does not use: the list of the page and the register."""

from datetime import date

from conftest import register_sections, register_tables

from tracker.display import formats
from tracker.display.unused_sources import (
    SOURCE_GROUPS,
    SourceGroup,
    UnusedSource,
    group_table,
)

USED = "In the data"
"""The section of the register that the page shows elsewhere, from `SOURCES`."""

MODULE = "src/tracker/display/unused_sources.py"


def test_the_module_lists_each_source_of_the_register_that_is_not_in_the_data():
    listed = {
        " | ".join(
            [
                group.heading,
                f"Source: {source.name}",
                f"{group.reason_label}: {source.reason}",
                f"Checked: {formats.day_month_year(source.checked)}"
                if source.checked
                else "Checked: not checked",
            ]
        )
        for group in SOURCE_GROUPS
        for source in group.sources
    }
    register = {
        " | ".join(
            [heading, *(f"{c}: {cell}" for c, cell in row.items() if c != "Licence")]
        )
        for heading, rows in register_tables().items()
        if heading != USED
        for row in rows
    }

    missing, extra = sorted(register - listed), sorted(listed - register)
    assert not (missing or extra), "\n".join(
        [
            f"{MODULE} must hold the rows of docs/sources.md.",
            "Rows to add to the module, or to correct:",
            *missing,
            "Rows of the module that the register does not have:",
            *extra,
        ]
    )


def test_each_group_has_the_text_that_the_register_gives_above_its_table():
    definitions = {group.heading: group.definition for group in SOURCE_GROUPS}

    assert definitions == {
        heading: " ".join(body.partition("\n|")[0].split())
        for heading, body in register_sections().items()
        if heading != USED
    }, f"Copy the text of docs/sources.md (right) into {MODULE} (left)."


def test_the_table_of_a_group_links_the_docs_site_and_writes_each_date():
    group = SourceGroup(
        heading="Not used",
        definition="",
        reason_label=SOURCE_GROUPS[0].reason_label,
        sources=(
            UnusedSource("One", "[Refused](permissions.md)", date(2026, 12, 8)),
            UnusedSource(
                "[Two](decisions/0004-deduplication.md#the-rule)",
                "[CC0](https://example.org/LICENSE.md)",
                None,
            ),
        ),
    )

    table = group_table(group)

    docs = "https://hybrid-tracker.readthedocs.io/en/latest"
    assert table.to_dict("list") == {
        "Source": ["One", f"[Two]({docs}/decisions/0004-deduplication.html#the-rule)"],
        "Terms today": [
            f"[Refused]({docs}/permissions.html)",
            "[CC0](https://example.org/LICENSE.md)",
        ],
        "Checked": ["8\u00a0December\u00a02026", "not checked"],
    }
