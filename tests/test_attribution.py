"""CC BY duty: every source is credited where the data is distributed.

That is the README and the two generated dataset cards.
"""

from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from conftest import ROOT

from tracker.build import family_sources
from tracker.errors import UserError
from tracker.publish import LICENCES, render_card, versions_path
from tracker.schema import SCHEMA_VERSION
from tracker.sources import FAMILIES, REFERENCES, SOURCES

FILES = {
    "events.parquet",
    "sources.parquet",
    "quality.parquet",
    "threat_actors.parquet",
}
NC_CITATION = "Example Institute, a NonCommercial register of incidents."


def one_line(path: Path) -> str:
    """The file text with every run of whitespace folded, so wrapped lines match."""
    return " ".join(path.read_text(encoding="utf-8").split())


def test_readme_credits_every_source():
    text = one_line(ROOT / "README.md")
    for source in SOURCES.values():
        assert source.citation in text
        assert source.homepage in text
        assert source.licence in text


def test_readme_credits_every_reference_dataset_with_its_licence_page():
    text = one_line(ROOT / "README.md")
    for reference in REFERENCES.values():
        assert reference.citation in text
        assert reference.homepage in text
        assert reference.licence in text
        assert reference.licence_url in text


@pytest.fixture
def nc_source(monkeypatch):
    """A registry with one extra source whose licence is NonCommercial."""
    source = replace(
        SOURCES["eodi"],
        title="Example NonCommercial register",
        homepage="https://example.org/nc-register",
        licence="CC BY-NC 4.0",
        family="nc",
        citation=NC_CITATION,
    )
    monkeypatch.setitem(SOURCES, "example_nc", source)
    return source


def split(card: str) -> tuple[dict, str]:
    """The front matter of a card as a dict, and its body on one line."""
    _, front_matter, body = card.split("---\n", 2)
    return yaml.safe_load(front_matter), " ".join(body.split())


def card_problems(family: str, card: str) -> list[str]:
    """What the card of `family` gets wrong about credits.

    A source that the family holds must be credited with its citation and its
    homepage. A source that the family does not hold must not appear.
    """
    _, text = split(card)
    held = family_sources(family)
    problems = []
    for name, source in SOURCES.items():
        credited = source.citation in text and source.homepage in text
        if name in held and not credited:
            problems.append(f"{name} is missing")
        if name not in held and (source.citation in text or source.homepage in text):
            problems.append(f"{name} must be absent")
    for reference in REFERENCES.values():
        if (family == "nc" or reference.family == family) and not (
            reference.citation in text and reference.homepage in text
        ):
            problems.append(f"{reference.title} is missing")
    return problems


@pytest.mark.parametrize("family", FAMILIES)
def test_each_card_credits_every_source_and_reference_dataset_it_must(family):
    card = render_card(family, FILES)

    assert card_problems(family, card) == []
    assert split(card)[0]["license"] == LICENCES[family]
    assert "\n## Versions\n" in card


def test_an_open_source_is_credited_in_both_cards(nc_source):
    for family in FAMILIES:
        text = split(render_card(family, FILES))[1]
        for source in SOURCES.values():
            if source.family == "open":
                assert source.citation in text
                assert source.homepage in text


def test_an_nc_source_is_in_the_nc_card_only(nc_source):
    open_card = render_card("open", FILES)
    nc_card = render_card("nc", FILES)

    assert NC_CITATION not in open_card
    assert nc_source.homepage not in open_card
    assert NC_CITATION in split(nc_card)[1]
    assert card_problems("open", open_card) == []
    assert card_problems("nc", nc_card) == []
    assert split(nc_card)[0]["license"] == "cc-by-nc-4.0"


def test_the_check_fails_when_a_source_is_missing_from_a_card_where_it_must_be(
    nc_source,
):
    card = render_card("nc", FILES)

    assert card_problems("nc", card.replace(NC_CITATION, "")) == [
        "example_nc is missing"
    ]
    first = SOURCES["eodi"].citation
    assert card_problems("nc", card.replace(first, "")) == ["eodi is missing"]
    assert card_problems("open", render_card("open", FILES).replace(first, "")) == [
        "eodi is missing"
    ]
    assert sorted(card_problems("open", card)) == [
        "cedb must be absent",
        "eurepoc must be absent",
        "example_nc must be absent",
        "stanford must be absent",
    ]


@pytest.mark.parametrize("family", FAMILIES)
def test_a_card_without_a_versions_section_is_refused(family):
    with pytest.raises(UserError, match="Versions"):
        render_card(family, FILES, versions="Some text with no heading.\n")


def test_the_open_versions_say_that_old_tags_hold_csv_files():
    text = one_line(versions_path("open"))

    assert "no `events.parquet`" in text
    assert "`v1.0.0`" in text
    assert "`v2.0.0`" in text


def test_the_configs_declare_only_the_files_that_exist():
    front_matter, _ = split(render_card("open", {"events.parquet", "sources.parquet"}))

    configs = front_matter["configs"]
    assert [config["config_name"] for config in configs] == ["events", "sources"]
    assert [config.get("default") for config in configs] == [True, None]
    assert configs[0]["data_files"] == [{"split": "train", "path": "events.parquet"}]
    with_quality = split(render_card("open", FILES - {"threat_actors.parquet"}))[0][
        "configs"
    ]
    assert [config["config_name"] for config in with_quality] == [
        "events",
        "sources",
        "quality",
    ]


def test_the_open_card_declares_threat_actors_and_credits_the_misp_galaxy():
    front_matter, text = split(render_card("open", FILES))

    assert "threat_actors" in [c["config_name"] for c in front_matter["configs"]]
    assert "MISP galaxy (MISP Project / CIRCL)" in text
    assert REFERENCES["misp_galaxy"].citation in text
    assert "CC0 1.0" in text


def test_the_open_card_lists_the_curated_countries_with_their_reserve_and_links():
    _, text = split(render_card("open", FILES))

    assert "## Curated countries" in text
    assert "not from the MISP galaxy" in text
    assert (
        '| Killnet | RU | "likely based in Russia" | '
        "[Flashpoint](https://www.flashpoint.io/blog/killnet), "
        "[Mandiant](https://cloud.google.com/blog/topics/threat-intelligence/"
        "killnet-new-capabilities-older-tactics/) |"
    ) in text
    assert (
        '"including against the main instigators living in the Russian Federation"'
        in text
    )
    assert "[Eurojust](" in text
    assert "[Europol](" in text


def test_a_card_without_the_threat_actors_file_has_no_such_config_or_countries():
    front_matter, text = split(render_card("open", FILES - {"threat_actors.parquet"}))
    _, nc_text = split(render_card("nc", FILES - {"threat_actors.parquet"}))

    assert "threat_actors" not in [c["config_name"] for c in front_matter["configs"]]
    assert "Curated countries" not in text
    assert "Curated countries" not in nc_text


def headings(family):
    text = versions_path(family).read_text(encoding="utf-8")
    return [line[4:].strip() for line in text.splitlines() if line.startswith("### ")]


def as_numbers(version):
    return tuple(int(part) for part in version.split("."))


@pytest.mark.parametrize("family", FAMILIES)
def test_the_newest_versions_section_of_each_card_is_the_schema_version(family):
    assert headings(family)[0] == SCHEMA_VERSION


def test_the_versions_files_keep_their_order_and_the_nc_range():
    open_headings = headings("open")
    nc_headings = headings("nc")

    for found in (open_headings, nc_headings):
        numbers = [as_numbers(version) for version in found]
        assert numbers == sorted(set(numbers), reverse=True)
    assert nc_headings[-1] == "2.1.0"
    assert set(nc_headings) <= set(open_headings)


def test_the_nc_card_gets_no_threat_actors_config_or_section_from_a_stray_file():
    front_matter, text = split(render_card("nc", FILES))

    assert "threat_actors" not in [c["config_name"] for c in front_matter["configs"]]
    assert "Curated countries" not in text


def test_the_nc_card_credits_stanford_states_the_area_and_the_seven_days():
    nc = split(render_card("nc", FILES | {"gnss_interference/2026-11.parquet"}))
    open_card = split(render_card("open", FILES))[1]
    citation = SOURCES["stanford"].citation

    assert citation in nc[1]
    assert citation not in open_card
    assert "latitude 34 to 72 and longitude -25 to 45" in nc[1]
    assert "The last 7 days of the table may still change" in nc[1]
    assert "aircraft-hours" in nc[1]
    assert "GNSS interference" not in open_card


def test_the_nc_card_says_which_sources_feed_events_and_which_the_context_table():
    nc = split(render_card("nc", FILES))[1]
    open_card = split(render_card("open", FILES))[1]

    assert "`events` (one row per event, from EODI, Leiden, EuRepoC and CEDB)" in nc
    assert (
        "`gnss_interference` (month files, one row per cell and day, from Stanford"
        in nc
    )
    assert "the sources listed in `sources`" not in nc
    assert (
        "`events` (one row per event, from the sources listed in `sources`)"
        in open_card
    )
    assert "`gnss_interference` (month files" not in open_card


def test_a_card_whose_published_sources_have_no_context_source_keeps_the_events_sentence():
    nc = split(render_card("nc", FILES, published=["eodi", "leiden"]))[1]

    assert "from the sources listed in `sources`" in nc
    assert "`gnss_interference` (month files" not in nc
