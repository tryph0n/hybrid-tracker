"""The section "How the data is made" of the Data and method page: its numbers and links."""

import re

import pytest
from conftest import FIXTURES, docs_anchors

from app import data_steps
from tracker import method
from tracker.schema import read_csv
from tracker.sources import DOCS_URL, SOURCES


def steps_text(listed_sources=tuple(SOURCES)) -> str:
    """The steps, with the anchor alone as the link to a section of the page."""
    return "\n".join(data_steps.steps(list(listed_sources), "#{}".format))


def number_in(pattern: str) -> float:
    """The one number that the steps show at the group of a pattern."""
    (shown,) = re.findall(pattern, steps_text())
    return float(shown)


def test_the_steps_state_the_numbers_that_the_data_run_uses():
    assert number_in(r"less than ([\d.]+) km") == method.DISTANCE_KM
    assert number_in(r"more than ([\d.]+)% of") / 100 == method.MAX_SHRINK
    assert number_in(r"more than ([\d.]+) days") == method.MAX_FETCH_AGE_DAYS


@pytest.mark.parametrize(
    ("anchor", "sample"),
    [
        pytest.param("labelled-sample", "dedup_pairs.csv", id="eodi-leiden"),
        pytest.param(
            "labelled-sample-of-the-cyber-events-database",
            "dedup_pairs_cedb.csv",
            id="eurepoc-cedb",
        ),
    ],
)
def test_the_steps_state_the_size_of_each_labelled_sample(anchor, sample):
    shown = number_in(rf"\[([\d,]+) pairs\]\([^)]+#{anchor}\)")

    assert shown == len(read_csv(FIXTURES / sample))


@pytest.mark.parametrize(
    ("missing", "absent", "present"),
    [
        ("eodi", "EODI", "CEDB"),
        ("leiden", "Leiden", "CEDB"),
        ("eurepoc", "EuRepoC", "Leiden"),
        ("cedb", "CEDB", "Leiden"),
    ],
)
def test_a_sample_shows_only_when_both_of_its_sources_have_published_rows(
    missing, absent, present
):
    text = steps_text(name for name in SOURCES if name != missing)

    assert absent not in text
    assert present in text


def test_the_seven_steps_each_link_a_page_of_the_docs():
    steps = steps_text().splitlines()

    assert len(steps) == 7
    assert [step for step in steps if f"]({DOCS_URL}" not in step] == []


def test_each_docs_link_of_the_steps_names_a_heading_of_its_page():
    links = re.findall(
        rf"\({re.escape(DOCS_URL)}([\w/-]+)\.html#([\w-]+)\)", steps_text()
    )

    assert links
    assert [
        f"{page}#{anchor}" for page, anchor in links if anchor not in docs_anchors(page)
    ] == []
