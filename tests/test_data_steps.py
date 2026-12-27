"""The section "How the data is made" of the Data and method page: its numbers and links."""

import re

import pytest
from conftest import FIXTURES

from app import data_steps
from tracker import method
from tracker.schema import read_csv
from tracker.sources import DOCS_URL, SOURCES


def steps_text() -> str:
    return "\n".join(data_steps.steps(list(SOURCES)))


def number_in(pattern: str) -> float:
    """The one number that the steps show at the group of a pattern."""
    (shown,) = re.findall(pattern, steps_text())
    return float(shown)


def test_the_steps_state_the_numbers_that_the_data_run_uses():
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


def test_the_seven_steps_each_link_a_page_of_the_docs():
    steps = steps_text().splitlines()

    assert len(steps) == 7
    assert [step for step in steps if f"]({DOCS_URL}" not in step] == []
