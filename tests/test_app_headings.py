"""The heading levels of the pages, read from the main area in order."""

import itertools

import pytest
from conftest import APP
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    clear_streamlit_cache,
    fake_hub,
)

LEVELS = {"title": 1, "header": 2, "subheader": 3}

PAGES = [
    "overview",
    "map",
    "countries",
    "actors",
    "events",
    "data",
    "about",
    "credits",
]


def headings(element) -> list[tuple[int, str]]:
    """The level and the text of each heading under an element, in page order."""
    found = []
    for child in element.children.values():
        if child.type in LEVELS:
            found.append((LEVELS[child.type], child.value))
        if hasattr(child, "children"):
            found.extend(headings(child))
    return found


def markdown_texts(element) -> list[str]:
    """The text of each markdown element under an element, cards and expanders included."""
    found = []
    for child in element.children.values():
        if child.type == "markdown":
            found.append(child.value)
        if hasattr(child, "children"):
            found.extend(markdown_texts(child))
    return found


def page_at(url_path: str) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=30)
    at._page_hash = calc_hash(url_path)
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


@pytest.mark.parametrize("url_path", PAGES)
def test_a_page_has_one_title_then_sections_and_sub_sections_with_no_skipped_level(
    sample_data_dir, url_path
):
    main = page_at(url_path).main
    found = headings(main)

    assert not [text for text in markdown_texts(main) if text.startswith("#")]
    levels = [level for level, _ in found]
    assert levels[0] == 1
    assert levels.count(1) == 1
    assert set(levels) <= {1, 2, 3}
    assert all(after - before <= 1 for before, after in itertools.pairwise(levels))


def test_the_incidents_at_a_place_and_in_a_country_only_are_level_three_under_where(
    sample_data_dir,
):
    found = headings(page_at("map").main)

    where = [n for n, (_, text) in enumerate(found) if text == "Where"]
    assert [found[n][0] for n in where] == [2]
    under = found[where[0] + 1 : where[0] + 3]
    assert [level for level, _ in under] == [3, 3]
    assert under[0][1].endswith("incidents at a place")


def test_the_overview_timeline_and_domain_chart_are_sections(sample_data_dir):
    found = headings(page_at("overview").main)

    assert (2, "Incidents per month") in found
    assert (2, "Incidents per domain") in found


def test_the_countries_page_has_two_sections_and_the_panels_of_a_country_are_sub_sections(
    sample_data_dir,
):
    found = headings(page_at("countries").main)

    assert found == [
        (1, "Countries affected"),
        (2, "Ranking of the states"),
        (2, "One country"),
        (3, "Incidents per month"),
        (3, "Domains"),
        (3, "Latest incidents"),
    ]
