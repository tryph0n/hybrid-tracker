"""The sections under "Each source" of the Data and method page."""

import re
from dataclasses import replace

import pytest

from app import data_sources
from app.data_sections import Item
from app.source_texts import REFERENCE_TEXTS, SOURCE_TEXTS
from app.source_texts.base import PageLink, ReferenceText, SourceText
from tracker.display.i18n import lazy_gettext

BOTH_DATASETS = (
    "Published in: [sam-bot/europe-hybrid-incidents]"
    "(https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents), "
    "[sam-bot/europe-hybrid-incidents-nc]"
    "(https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc)"
)


def parts(*records: Item) -> dict[str, list[Item]]:
    """The five parts of a section: these items in the first one, a word in the others."""
    others = ("files", "own_values", "mapping", "limits")
    return {
        "records": list(records),
        **{name: [Item((), lazy_gettext("Text."))] for name in others},
    }


def source_text(*records: Item) -> SourceText:
    """The text of a test source, with these items in its first part."""
    return SourceText(**parts(*records))


def reference_text(*families: str) -> ReferenceText:
    """The text of a test reference dataset that the datasets of these families hold."""
    return ReferenceText(
        **parts(Item((), lazy_gettext("Names."))),
        update=lazy_gettext("By hand"),
        families=families,
    )


def test_the_sections_follow_the_registry_with_the_reference_datasets_last(monkeypatch):
    texts = {name: source_text for name in ("leiden", "eurepoc", "eodi")}
    references = {name: reference_text for name in ("misp_galaxy", "geonames")}
    monkeypatch.setattr(data_sources, "SOURCE_TEXTS", texts)
    monkeypatch.setattr(data_sources, "REFERENCE_TEXTS", references)

    found = data_sources.sections(["eodi", "leiden"])

    assert [(section.anchor, section.heading) for section in found] == [
        ("eodi", "EODI — European Observatory of Drone Incidents"),
        ("leiden", "Leiden — Russian Operations Against Europe Dataset, 2022-2025"),
        ("geonames", "GeoNames populated places (cities500)"),
        ("misp_galaxy", "MISP galaxy, threat-actor cluster"),
    ]


def test_a_reference_dataset_gives_its_own_update_mode_and_the_datasets_that_hold_it(
    monkeypatch,
):
    references = {
        "geonames": reference_text,
        "misp_galaxy": lambda: reference_text("open", "nc"),
    }
    monkeypatch.setattr(data_sources, "SOURCE_TEXTS", {})
    monkeypatch.setattr(data_sources, "REFERENCE_TEXTS", references)

    geonames, misp = [section.texts[0] for section in data_sources.sections([])]

    assert geonames.splitlines() == [
        "Homepage: [https://www.geonames.org](https://www.geonames.org)  ",
        "Update: By hand  ",
        "Licence: [CC BY 4.0](https://download.geonames.org/export/dump/readme.txt)",
    ]
    assert misp.splitlines()[-1] == BOTH_DATASETS


def test_an_open_source_links_the_two_datasets_that_hold_its_rows(monkeypatch):
    monkeypatch.setattr(data_sources, "SOURCE_TEXTS", {"leiden": source_text})

    [leiden, *_] = data_sources.sections(["leiden"])

    assert leiden.texts[0].splitlines()[-1] == BOTH_DATASETS


def test_a_source_and_a_reference_dataset_can_each_link_a_page_and_need_not(
    monkeypatch,
):
    page = PageLink(path="credits", icon=":material/copyright:")
    sources = {"eodi": source_text, "leiden": lambda: replace(source_text(), page=page)}
    references = {
        "geonames": lambda: replace(reference_text(), page=page),
        "misp_galaxy": reference_text,
    }
    monkeypatch.setattr(data_sources, "SOURCE_TEXTS", sources)
    monkeypatch.setattr(data_sources, "REFERENCE_TEXTS", references)

    found = data_sources.sections(["eodi", "leiden"])

    assert {section.anchor: section.page for section in found} == {
        "eodi": None,
        "leiden": page,
        "geonames": page,
        "misp_galaxy": None,
    }


@pytest.mark.parametrize("key", [*SOURCE_TEXTS, *REFERENCE_TEXTS])
def test_each_part_of_a_section_links_a_page_where_a_reader_can_check_it(key):
    [parts] = [
        section.texts[1:]
        for section in data_sources.sections([key])
        if section.anchor == key
    ]

    assert [bool(re.search(r"\]\((https://|#)", part)) for part in parts] == [True] * 5


def test_a_part_with_no_sentence_to_show_is_left_out():
    text = source_text(Item(("leiden",), lazy_gettext("Leiden is not listed.")))

    paragraphs = data_sources.paragraphs(text, ["eodi"])

    assert paragraphs == [
        "**Files.** Text.",
        "**How the source sets its values.** Text.",
        "**What the project changes.** Text.",
        "**Limits.** Text.",
    ]
