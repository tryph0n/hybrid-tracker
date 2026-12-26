"""The licence record: every registry entry has one, and docs/sources.md lists it."""

import pytest
from conftest import ROOT

from tracker.sources import (
    FAMILIES,
    REFERENCES,
    REPOSITORY_URL,
    SOURCES,
    credit_lines,
)

ENTRIES = {f"source {k}": v for k, v in SOURCES.items()} | {
    f"reference {k}": v for k, v in REFERENCES.items()
}
FIELDS = ("licence", "family", "licence_page", "citation")


def problems(entry) -> list[str]:
    """The licence fields of a registry entry that are empty or invalid."""
    found = [field for field in FIELDS if not getattr(entry, field).strip()]
    if entry.family not in FAMILIES:
        found.append("family")
    return found


def in_the_data() -> dict[str, tuple[str, str]]:
    """The dataset and the licence link of each key of the section "In the data"."""
    text = (ROOT / "docs" / "sources.md").read_text(encoding="utf-8")
    section = text.split("## In the data\n", 1)[1].split("\n## ", 1)[0]
    rows = [line.strip("| ").split(" | ") for line in section.splitlines()]
    return {
        row[1].strip("`"): (row[2], row[3].rsplit("](", 1)[1].rstrip(")"))
        for row in rows
        if len(row) == 5 and row[1].startswith("`")
    }


@pytest.mark.parametrize("entry", ENTRIES.values(), ids=ENTRIES.keys())
def test_entry_records_its_licence(entry):
    assert problems(entry) == []


def test_in_the_data_lists_each_entry_with_its_key_its_dataset_and_its_licence_page():
    expected = {
        key: (
            "both" if entry.family == "open" else "NonCommercial",
            # A page of this site has a relative link.
            entry.licence_page.removeprefix(f"{REPOSITORY_URL}/blob/main/docs/"),
        )
        for key, entry in {**SOURCES, **REFERENCES}.items()
    }
    assert in_the_data() == expected


def test_eurepoc_and_cedb_come_after_the_sources_that_they_are_deduplicated_against():
    order = list(SOURCES)
    assert order.index("eurepoc") > order.index("eodi")
    assert order.index("eurepoc") > order.index("leiden")
    assert order.index("cedb") > order.index("eurepoc")
    assert order.index("cedb") < order.index("stanford")


@pytest.mark.parametrize(
    "source",
    [source for source in SOURCES.values() if source.kind == "static"],
    ids=[name for name, source in SOURCES.items() if source.kind == "static"],
)
def test_a_static_source_says_why_it_stops(source):
    assert source.gap_reason.strip()


def test_the_nc_credit_lines_name_the_published_sources_and_every_reference():
    entries = {**SOURCES, **REFERENCES}
    text = "\n".join(credit_lines("nc", ["eurepoc"]))

    for key in ["eurepoc", *REFERENCES]:
        assert entries[key].citation in text
    assert SOURCES["eodi"].citation not in text
