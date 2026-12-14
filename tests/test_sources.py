"""The licence record: every registry entry has one, and docs/sources.md lists it."""

import pytest
from conftest import ROOT

from tracker.sources import FAMILIES, REFERENCES, SOURCES, credit_lines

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


def usable_group() -> str:
    """The text of the "Use now" section of docs/sources.md."""
    text = (ROOT / "docs" / "sources.md").read_text(encoding="utf-8")
    return text.split("## Use now\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.parametrize("entry", ENTRIES.values(), ids=ENTRIES.keys())
def test_entry_records_its_licence(entry):
    assert problems(entry) == []


@pytest.mark.parametrize("entry", ENTRIES.values(), ids=ENTRIES.keys())
def test_entry_is_listed_in_the_use_now_group(entry):
    assert entry.licence_page in usable_group()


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


@pytest.mark.parametrize(
    ("family", "names", "credited", "not_credited"),
    [
        ("open", ["eodi", "eurepoc"], {"eodi", *REFERENCES}, {"eurepoc"}),
        ("nc", ["eurepoc"], {"eurepoc", *REFERENCES}, {"eodi"}),
    ],
    ids=["open-file-skips-the-nc-source", "nc-file-credits-every-reference"],
)
def test_the_credit_lines_of_a_family_name_its_published_sources_and_references(
    family, names, credited, not_credited
):
    entries = {**SOURCES, **REFERENCES}
    text = "\n".join(credit_lines(family, names))

    for key in credited:
        assert entries[key].citation in text
    for key in not_credited:
        assert entries[key].citation not in text
