"""CC BY duty: every source is credited where the data is distributed.

That is the README and the two generated dataset cards.
"""

import re
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from conftest import ROOT

from app import page_about
from tracker.errors import UserError
from tracker.layout import GNSS_LAYER_FILE
from tracker.pipeline.card import TITLES, render_card, versions_path
from tracker.reference import actors
from tracker.schema import SCHEMA_VERSION
from tracker.sources import (
    DATASETS,
    FAMILIES,
    MAINTAINER,
    REFERENCES,
    SOURCES,
    credit_lines,
    euvsdisinfo,
    family_sources,
    stanford,
)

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


def readme_credit_items() -> list[str]:
    """The items of the list under "Licence and credits", each on one line."""
    section = (ROOT / "README.md").read_text(encoding="utf-8")
    section = section.split("## Licence and credits")[1]
    items = re.split(r"\n(?=- )", section)[1:]
    return [" ".join(item.split("\n\n")[0].split()) for item in items]


@pytest.mark.parametrize("name", SOURCES)
def test_readme_credits_every_source(name):
    source = SOURCES[name]
    text = one_line(ROOT / "README.md")
    (credit,) = [
        item
        for item in readme_credit_items()
        if item.startswith(f"- {source.citation}")
    ]

    assert source.licence in credit
    assert source.homepage in text


def test_readme_credits_every_reference_with_its_licence_page():
    paragraphs = [
        " ".join(block.split())
        for block in (ROOT / "README.md").read_text(encoding="utf-8").split("\n\n")
    ]
    for reference in REFERENCES.values():
        (credit,) = [p for p in paragraphs if reference.citation in p]
        assert reference.homepage in credit
        assert reference.licence in credit
        assert reference.licence_url in credit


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
    homepage. A source that the family does not hold must not appear. A reference
    dataset must be credited with its citation, its homepage and, right after
    the citation, its licence.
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
        if (family == "nc" or reference.family == family) and (
            f"{reference.citation} {reference.licence}" not in text
        ):
            problems.append(f"{reference.title} has no licence after its citation")
    return problems


@pytest.mark.parametrize(
    ("family", "licence"), [("open", "cc-by-4.0"), ("nc", "cc-by-nc-4.0")]
)
def test_each_card_credits_every_source_and_reference_dataset_it_must(family, licence):
    card = render_card(family, FILES)

    assert card_problems(family, card) == []
    assert split(card)[0]["license"] == licence
    assert "\n## Versions\n" in card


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
    assert "example_nc must be absent" in card_problems("open", card)
    misp = REFERENCES["misp_galaxy"]
    no_licence = render_card("open", FILES).replace(
        f"{misp.citation} {misp.licence}", misp.citation
    )
    assert card_problems("open", no_licence) == [
        f"{misp.title} has no licence after its citation"
    ]


def test_a_card_without_a_versions_section_is_refused():
    with pytest.raises(UserError, match="Versions"):
        render_card("open", FILES, versions="Some text with no heading.\n")


def test_the_open_versions_say_that_old_tags_hold_csv_files():
    text = one_line(versions_path("open"))

    assert "no `events.parquet`" in text
    assert "`v1.0.0`" in text
    assert "`v2.0.0`" in text


@pytest.mark.parametrize(
    ("files", "names"),
    [
        ({"events.parquet", "sources.parquet"}, ["events", "sources"]),
        (FILES - {"threat_actors.parquet"}, ["events", "sources", "quality"]),
        (FILES, ["events", "sources", "quality", "threat_actors"]),
        (
            FILES | {GNSS_LAYER_FILE},
            ["events", "sources", "quality", "threat_actors", "gnss_layer"],
        ),
    ],
    ids=["events-and-sources", "with-quality", "with-threat-actors", "with-gnss-layer"],
)
def test_the_configs_declare_only_the_files_that_exist(files, names):
    configs = split(render_card("open", files))[0]["configs"]

    assert [config["config_name"] for config in configs] == names
    assert configs[0]["default"] is True
    assert configs[0]["data_files"] == [{"split": "train", "path": "events.parquet"}]


def curation_line(actor, country=None):
    """A curated line; a country comes with its reserve and its two sources."""
    if country is None:
        return actors.Curation(actor)
    return actors.Curation(
        actor,
        country,
        f"https://example.org/{actor}/country",
        f"{actor} News",
        f"{actor} is based in {country}",
        f"https://example.org/{actor}/stance",
        f"{actor} Press",
        f"{actor} is pro-Russian",
    )


@pytest.mark.parametrize("family", FAMILIES)
def test_each_card_lists_the_curated_countries_in_case_folded_order(family):
    curation = [
        curation_line("Beta Crew", "RU"),
        curation_line("No Country"),
        curation_line("alpha front", "BY"),
    ]

    text = split(render_card(family, FILES, curation=curation))[1]

    assert "## Curated countries" in text
    assert "not from the MISP galaxy" in text
    assert (
        '| alpha front | BY | "alpha front is based in BY" | '
        "[alpha front News](https://example.org/alpha front/country), "
        "[alpha front Press](https://example.org/alpha front/stance) | "
        '| Beta Crew | RU | "Beta Crew is based in RU" | '
        "[Beta Crew News](https://example.org/Beta Crew/country), "
        "[Beta Crew Press](https://example.org/Beta Crew/stance) |"
    ) in text
    assert "No Country" not in text


def test_a_curation_with_no_country_gives_no_section():
    text = split(render_card("open", FILES, curation=[curation_line("No Country")]))[1]

    assert "Curated countries" not in text


def test_a_card_without_the_threat_actors_file_has_no_such_config_or_countries():
    front_matter, text = split(render_card("open", FILES - {"threat_actors.parquet"}))

    assert "threat_actors" not in [c["config_name"] for c in front_matter["configs"]]
    assert "Curated countries" not in text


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


@pytest.mark.parametrize("family", FAMILIES)
def test_each_card_lists_the_threat_actors_config_and_names_it_in_its_tables(family):
    front_matter, text = split(render_card(family, FILES))

    assert "threat_actors" in [c["config_name"] for c in front_matter["configs"]]
    assert ", in the open dataset, `threat_actors`" not in text
    assert (
        "| `threat_actors` | one row per threat group, with its aliases and country "
        "| the MISP galaxy and the curation of the project | `threat_actors.parquet` |"
    ) in text


def test_the_nc_card_credits_stanford_states_the_area_and_the_seven_days():
    nc = split(render_card("nc", FILES))
    open_card = split(render_card("open", FILES))[1]

    assert "latitude 34 to 72 and longitude -25 to 45" in nc[1]
    assert "The last 7 days of the table may still change" in nc[1]
    assert "aircraft-hours" in nc[1]
    assert "GNSS interference" not in open_card


def test_the_card_numbers_follow_the_constants_of_the_sources(monkeypatch):
    monkeypatch.setattr(euvsdisinfo, "HEAD_DAYS", 21)
    monkeypatch.setattr(euvsdisinfo, "FULL_INTERVAL", timedelta(days=10))
    monkeypatch.setattr(stanford, "RECHECK_DAYS", 5)

    nc = " ".join(split(render_card("nc", FILES))[1].split())
    open_card = " ".join(split(render_card("open", FILES))[1].split())

    assert "The last 5 days of the table may still change" in nc
    for text in (nc, open_card):
        assert "Each run reads the last 21 days again" in text
        assert "dated before the last 21 days that it edits" in text
        assert text.count("every 10 or 11 days") == 2
        assert "7 or 8 days" not in text
        assert "30 days" not in text


def test_the_gnss_section_states_the_refetch_rule_and_links_the_dictionary():
    text = " ".join(split(render_card("nc", FILES))[1].split())

    assert "each run fetches these days again" in text
    assert "only when the file of the source changed" in text
    assert "the newest stored file of each day" in text
    assert "temporarily unavailable" not in text
    assert (
        "(https://hybrid-tracker.readthedocs.io/en/latest/data-dictionary.html#gnss-interference)"
        in text
    )


def test_the_nc_card_says_which_sources_feed_events_and_which_the_context_table():
    published = ["eodi", "eurepoc", "cedb", "stanford"]
    nc = split(render_card("nc", FILES, published=published))[1]

    assert "| `events` | one row per event | EODI, EuRepoC and CEDB |" in nc
    assert "Leiden" not in nc
    assert (
        "| `gnss_interference` | one row per cell and day; it has no event "
        "| Stanford | `gnss_interference/<YYYY>-<MM>.parquet` |"
    ) in nc
    assert "Tables:" not in nc


def test_a_card_whose_published_sources_have_no_context_source_has_no_context_row():
    nc = split(render_card("nc", FILES, published=["eodi", "leiden"]))[1]

    assert "| `events` | one row per event | EODI and Leiden |" in nc
    assert "| `sources` | one row per published source | EODI and Leiden |" in nc
    assert "| `gnss_interference` |" not in nc


def test_the_quality_row_and_the_csv_line_follow_the_files_of_the_commit():
    without = split(render_card("open", FILES - {"quality.parquet"}))[1]
    with_csv = split(render_card("open", FILES | {"events.csv"}))[1]
    plain = split(render_card("open", FILES))[1]

    assert "| `quality` |" not in without
    assert "| `quality` | one row per source and per run |" in plain
    assert "when present" not in plain + without
    assert "`events.parquet`, `events.csv` |" in with_csv
    assert "holds the same rows and columns as `events.parquet`" in with_csv
    assert "holds the same rows and columns" not in plain
    assert "`events.parquet`, `events.csv` |" not in plain


def test_the_card_gives_the_schema_version_and_the_update_rule(monkeypatch):
    monkeypatch.setattr("tracker.pipeline.card.SCHEMA_VERSION", "9.9.9")
    text = split(render_card("open", FILES))[1]

    assert "Schema version: 9.9.9 (see [Versions](#versions))." in text
    assert "The column `kind` of `sources`" in text
    assert not re.search(
        r"\d{1,2}:\d{2}|UTC", text.split("## Tables")[1].split("## ")[0]
    )


@pytest.mark.parametrize(
    ("family", "published", "events"),
    [
        ("open", ["eodi", "leiden", "euvsdisinfo"], "EODI and Leiden"),
        ("nc", ["eodi", "stanford", "euvsdisinfo"], "EODI"),
    ],
    ids=["open-card", "nc-card-with-stanford"],
)
def test_each_card_names_the_euvsdisinfo_table_with_one_row_per_case_and_no_event(
    family, published, events
):
    text = split(render_card(family, FILES, published=published))[1]

    assert f"| `events` | one row per event | {events} |" in text
    assert (
        "| `disinformation_cases` | one row per case; it has no event | EUvsDisinfo "
        "| `disinformation_cases/<YYYY>-<MM>.parquet` |"
    ) in text


@pytest.mark.parametrize("family", ["open", "nc"])
def test_each_card_has_the_disinformation_section_with_its_words_and_two_limits(
    family,
):
    text = split(render_card(family, FILES))[1]
    section = " ".join(
        text.split("## Disinformation cases")[1].split("\n## ")[0].split()
    )

    for column in (
        "`case_id`",
        "`day`",
        "`countries_discussed`",
        "`title`",
        "`url`",
    ):
        assert column in section
    assert "a published claim, not an incident" in section
    assert "A region (for example `EU` or `Europe`) or a former state" in section
    assert (
        "gives no country code, so a case that names only these has an empty cell"
        in section
    )
    assert "dated from 1 January 2022" in section
    assert "A case that EUvsDisinfo removes stays in the table" in section
    assert (
        "a case dated before the last 30 days that it edits keeps its stored version"
        in section
    )
    assert "keeps its stored version, until the next complete full read" in section
    assert "can miss one other case" in section
    assert "(https://www.eeas.europa.eu/eeas/legal-notice_en#1229)" in section
    assert section.count("Two limits:") == 1
    assert (
        "(https://hybrid-tracker.readthedocs.io/en/latest/data-dictionary.html"
        "#disinformation-cases)"
    ) in section
    assert "3. " not in section


def test_a_card_without_euvsdisinfo_has_no_disinformation_section():
    text = split(render_card("open", FILES, published=["eodi", "leiden"]))[1]

    assert "Disinformation cases" not in text


@pytest.mark.parametrize(
    ("family", "other_id", "other_licence"),
    [
        ("open", "sam-bot/europe-hybrid-incidents-nc", "CC BY-NC 4.0"),
        ("nc", "sam-bot/europe-hybrid-incidents", "CC BY 4.0"),
    ],
)
def test_each_card_has_a_links_section_with_the_other_dataset_and_its_licence(
    family, other_id, other_licence
):
    text = split(render_card(family, FILES))[1]
    links = text[text.index("## Links") : text.index("## Quick start")]

    assert f"(https://huggingface.co/datasets/{other_id}), {other_licence}" in links
    assert "(https://tryph0n.github.io/hybrid-tracker/)" in links
    assert "onrender.com" not in links
    assert (
        "https://hybrid-tracker.readthedocs.io/en/latest/high-level-design.html"
        in links
    )
    assert (
        "https://github.com/tryph0n/hybrid-tracker/issues/new?template=data-error.yml"
        in links
    )
    assert text.index("## Links") < text.index("## Sources and licence")


@pytest.mark.parametrize(
    ("family", "dataset"),
    [
        ("open", "sam-bot/europe-hybrid-incidents"),
        ("nc", "sam-bot/europe-hybrid-incidents-nc"),
    ],
)
def test_the_quick_start_reads_events_of_its_dataset_and_globs_a_month_table_only_when_held(
    family, dataset
):
    plain = split(render_card(family, FILES))[1]
    with_month = split(
        render_card(family, FILES | {"disinformation_cases/2026-12.parquet"})
    )[1]

    assert f'pd.read_parquet("hf://datasets/{dataset}/events.parquet")' in plain
    assert 'events["is_canonical"]' in plain
    assert "duckdb" not in plain
    assert "https://hybrid-tracker.readthedocs.io/en/latest/load-the-data.html" in plain
    assert (ROOT / "docs" / "load-the-data.md").exists()
    assert f"'hf://datasets/{dataset}/disinformation_cases/*.parquet'" in with_month


def test_each_dictionary_link_of_a_card_names_a_heading_of_the_dictionary():
    headings = {
        line[3:].strip().lower().replace(" ", "-")
        for line in (ROOT / "docs" / "data-dictionary.md")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.startswith("## ")
    }
    for family in FAMILIES:
        text = split(
            render_card(family, FILES | {"disinformation_cases/2026-12.parquet"})
        )[1]
        limits = text[
            text.index("## Before you use the data") : text.index(
                "## Sources and licence"
            )
        ]
        anchors = re.findall(r"data-dictionary\.html#([a-z-]+)", text)

        assert "`is_canonical` is true" in limits
        assert len(anchors) >= 5
        assert set(anchors) <= headings


@pytest.mark.parametrize("family", FAMILIES)
def test_approximate_coordinates_sit_in_the_limits_and_not_under_the_licence(family):
    text = split(render_card(family, FILES))[1]
    limits = text[
        text.index("## Before you use the data") : text.index("## Sources and licence")
    ]
    licence = text[text.index("## Sources and licence") :]

    assert "When no town matches, `lat` and `lon` stay empty" in limits
    assert "Approximate coordinates" not in licence


def test_the_readme_says_that_a_place_with_no_matching_town_keeps_no_coordinates():
    readme = one_line(ROOT / "README.md")

    assert "When no town matches, `lat` and `lon` stay empty" in readme


OPEN_TAGS = [
    "drones",
    "europe",
    "hybrid-threats",
    "sabotage",
    "disinformation",
    "osint",
    "open-data",
]
NC_TAGS = [*OPEN_TAGS[:-1], "cybersecurity"]


@pytest.mark.parametrize(("family", "tags"), [("open", OPEN_TAGS), ("nc", NC_TAGS)])
def test_each_card_has_the_tags_of_its_family(family, tags):
    assert split(render_card(family, FILES))[0]["tags"] == tags


def test_the_modified_list_has_one_line_per_kind_of_data_that_the_dataset_holds():
    everything = split(
        render_card("nc", FILES, published=["eodi", "stanford", "euvsdisinfo"])
    )[1]
    events_only = split(render_card("nc", FILES, published=["eodi", "leiden"]))[1]

    for text, lines in [(everything, 3), (events_only, 1)]:
        section = text.split("changes the data of the sources:")[1].split(
            "Reuse must credit"
        )[0]
        assert section.count("- ") == lines
    assert "- Events: the events of each source are mapped" in events_only
    assert "- EUvsDisinfo cases: the cases keep only the id" in everything
    assert "- Stanford GNSS interference: only the cells" in everything
    assert "are those of the source, not a sum made by the project" in everything
    assert "EUvsDisinfo cases" not in events_only
    assert "Stanford GNSS interference" not in events_only


@pytest.mark.parametrize(
    ("name", "ending"),
    [
        ("eodi", "drone incidents in Europe. CC BY 4.0. <https://droneobservatory.eu>"),
        ("leiden", "V4. CC BY 4.0. <https://doi.org/10.7910/DVN/TQ0FMQ>"),
        ("stanford", "rfi.stanford.edu. CC BY-NC 4.0. <https://rfi.stanford.edu>"),
        ("eurepoc", "zenodo.14965395. CC BY-NC 4.0."),
        (
            "cedb",
            "17(3), 17-31. Non-commercial use, by written permission of 2 December 2026.",
        ),
        (
            "euvsdisinfo",
            (
                "disinformation-cases/. Reuse authorised with acknowledgement of "
                "the source (EEAS legal notice)."
            ),
        ),
    ],
)
def test_a_credit_line_ends_with_the_homepage_only_when_its_citation_lacks_it(
    name, ending
):
    citation = SOURCES[name].citation.rstrip(".")
    (line,) = [line for line in credit_lines("nc") if citation in line]

    assert line.endswith(ending)
    assert ".." not in line


@pytest.mark.parametrize("key", REFERENCES)
def test_the_credit_line_of_a_reference_does_not_repeat_its_homepage(key):
    citation = REFERENCES[key].citation
    (line,) = [line for line in credit_lines("nc") if citation in line]

    assert f"<{REFERENCES[key].homepage}>" not in line


@pytest.mark.parametrize("name", ["cedb", "euvsdisinfo"])
def test_the_readme_credit_of_a_citation_with_its_homepage_does_not_repeat_it(name):
    text = one_line(ROOT / "README.md")

    assert f"<{SOURCES[name].homepage}>" not in text


@pytest.mark.parametrize(
    ("family", "key"),
    [("open", "europe_hybrid_incidents"), ("nc", "europe_hybrid_incidents_nc")],
)
def test_each_card_has_the_citation_block_of_its_own_dataset(family, key, monkeypatch):
    monkeypatch.setattr("tracker.pipeline.card.SCHEMA_VERSION", "9.9.9")
    card = render_card(family, FILES)
    dataset = DATASETS[family]
    block = card.split("```bibtex\n")[1].split("```")[0]

    assert block == (
        f"@misc{{{key},\n"
        f"  author = {{{MAINTAINER}}},\n"
        f"  title = {{{TITLES[family]}}},\n"
        "  year = {2026},\n"
        f"  url = {{https://huggingface.co/datasets/{dataset}}},\n"
        "  note = {Schema version 9.9.9}\n"
        "}\n"
    )
    assert card.index("## Personal information") < card.index("## Citation")
    assert card.index("## Citation") < card.index("## Versions")


def test_the_about_page_the_readme_and_the_cards_name_one_maintainer():
    assert page_about.MAINTAINER is MAINTAINER
    assert f"Copyright 2026 {MAINTAINER}" in one_line(ROOT / "README.md")


@pytest.mark.parametrize("family", FAMILIES)
def test_each_card_names_both_kinds_of_persons_in_the_titles(family):
    text = split(render_card(family, FILES))[1]

    assert "## Personal information" in text
    assert "heads of state and government and other public figures" in text
    assert "by first name and the initial of the surname" in text
    assert "No column records data about a person" in text


def test_a_card_with_no_leiden_row_leaves_the_leiden_sentence_out():
    text = split(render_card("nc", FILES, published=["eodi"]))[1]

    assert "heads of state and government" in text


@pytest.mark.parametrize(
    ("family", "published", "rows", "files"),
    [
        (
            "open",
            None,
            "events, disinformation cases, sources, runs and threat groups",
            FILES,
        ),
        (
            "nc",
            None,
            (
                "events, GNSS interference cells, disinformation cases, sources, "
                "runs and threat groups"
            ),
            FILES,
        ),
        ("nc", ["eodi"], "events, sources, runs and threat groups", FILES),
        (
            "open",
            None,
            "events, disinformation cases and sources",
            {"events.parquet", "sources.parquet"},
        ),
        (
            "open",
            None,
            "events, disinformation cases, sources and runs",
            {"events.parquet", "sources.parquet", "quality.parquet"},
        ),
    ],
    ids=["open-card", "nc-card", "events-only", "no-runs-no-groups", "no-groups"],
)
def test_the_personal_information_rows_follow_the_tables_that_the_card_holds(
    family, published, rows, files
):
    text = split(render_card(family, files, published=published))[1]

    assert f"the rows are {rows}." in text


def test_the_nc_card_lists_the_gnss_layer_file_in_its_tables_when_it_is_published():
    files = FILES | {GNSS_LAYER_FILE}

    with_file = split(render_card("nc", files, published=["eodi", "stanford"]))
    without = split(render_card("nc", FILES, published=["eodi", "stanford"]))

    assert (
        "| `gnss_layer` | one row per period and GNSS interference cell "
        "| Stanford | `gnss_layer.parquet` |"
    ) in with_file[1]
    assert "| `gnss_layer` |" not in without[1]
