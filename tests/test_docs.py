"""The data dictionary, and the tables that docs/conf.py builds for it from the code."""

import importlib.util
import re

import pytest
from conftest import ROOT

from tracker import layout
from tracker.pipeline import quality
from tracker.pipeline.card import full_interval_days, intro_sentence
from tracker.schema import (
    ALLOWED_VALUES,
    CLUSTER_COLUMNS,
    COLUMNS,
    EUROPEAN_STATES,
    REQUIRED,
    SOURCE_COLUMNS,
)
from tracker.sources import CONTEXT_TABLES, euvsdisinfo, family_sources, stanford

DICTIONARY = ROOT / "docs" / "data-dictionary.md"
QUALITY_COLUMNS = list(
    dict.fromkeys(
        "empty_<column>" if column in quality.EMPTY_COLUMNS else column
        for column in quality.COLUMNS
    )
)
"""The columns of the quality file, with one name for the shares of empty cells."""


def load_conf():
    spec = importlib.util.spec_from_file_location("conf", ROOT / "docs" / "conf.py")
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    return conf


def table_rows(table: str) -> list[list[str]]:
    """The cells of each row of a Markdown table, without the two header lines."""
    rows = table.splitlines()[2:]
    return [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]


@pytest.mark.parametrize(
    ("name", "columns"),
    [
        pytest.param("columns_table", COLUMNS, id="events"),
        pytest.param("cluster_columns_table", CLUSTER_COLUMNS, id="clusters"),
        pytest.param("sources_table", SOURCE_COLUMNS, id="sources"),
        pytest.param("quality_table", QUALITY_COLUMNS, id="quality"),
    ],
)
def test_data_dictionary_describes_every_column(name, columns):
    table = table_rows(load_conf().myst_substitutions[name])

    assert [row[0].strip("`") for row in table] == columns
    assert [row[0] for row in table if not row[-1]] == []


@pytest.mark.parametrize(
    ("name", "never_empty"),
    [
        pytest.param("columns_table", REQUIRED, id="events"),
        pytest.param("cluster_columns_table", CLUSTER_COLUMNS, id="clusters"),
    ],
)
def test_data_dictionary_says_which_columns_are_required_and_their_values(
    name, never_empty
):
    for column, required, values, _ in table_rows(load_conf().myst_substitutions[name]):
        column = column.strip("`")
        assert required == ("yes" if column in never_empty else "no"), column
        assert bool(values) == (column in ALLOWED_VALUES), column


def test_the_tables_section_gives_the_dataset_of_each_published_file():
    section = DICTIONARY.read_text("utf-8").split("\n## Tables\n")[1].split("\n## ")[0]
    table = re.search(r"^\| File .*?\n\n", section, re.MULTILINE | re.DOTALL).group()
    described = {
        name: dataset
        for files, _, dataset in table_rows(table.strip())
        for name in re.findall(r"`([^`]+)`", files)
    }

    in_both = family_sources("open")
    expected = {
        value: "both"
        for name, value in vars(layout).items()
        if name.endswith("_FILE") and name != "CARD_FILE"
    }
    expected |= {
        f"{folder}/<YYYY>-<MM>.parquet": "both"
        if source in in_both
        else "NonCommercial"
        for source, folder in CONTEXT_TABLES.items()
    }
    expected[layout.GNSS_LAYER_FILE] = "NonCommercial"
    assert described == expected


def test_data_dictionary_names_each_state_of_the_scope():
    states = load_conf().myst_substitutions["european_states"]

    assert set(re.findall(r"\(`([A-Z]{2})`\)", states)) == EUROPEAN_STATES
    assert "Kosovo (`XK`)" in states


def test_data_dictionary_shows_each_text_that_conf_builds_for_it():
    page = DICTIONARY.read_text("utf-8")

    assert [
        name
        for name in load_conf().myst_substitutions
        if f"{{{{ {name} }}}}" not in page
    ] == []


def test_the_context_numbers_of_the_dictionary_come_from_the_constants_of_the_sources():
    substitutions = load_conf().myst_substitutions

    assert substitutions["lat_range"] == "34 to 72"
    assert substitutions["lon_range"] == "-25 to 45"
    assert substitutions["recheck_days"] == stanford.RECHECK_DAYS
    assert substitutions["start_day"] == "1 January 2022"
    assert substitutions["head_days"] == euvsdisinfo.HEAD_DAYS
    assert substitutions["full_interval"] == "7 or 8 days"
    assert substitutions["full_interval"] == full_interval_days()


@pytest.mark.parametrize(
    ("family", "expected"),
    [
        pytest.param(
            "nc",
            "Drone incidents, sabotage, cyber incidents and other events in Europe "
            "since 2022, compiled from open and NonCommercial datasets into one "
            "event table.",
            id="several-sentences-first-only",
        ),
        pytest.param(
            "open",
            "Drone incidents, sabotage and other events in Europe since 2022, "
            "compiled from open datasets into one event table.",
            id="one-sentence-kept-whole",
        ),
    ],
)
def test_intro_sentence_is_the_first_sentence_with_one_final_stop(family, expected):
    assert intro_sentence(family) == expected
