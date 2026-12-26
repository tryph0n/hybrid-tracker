"""The filter line and the date line under the title of the pages, run with AppTest."""

import pytest
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    APP,
    clear_streamlit_cache,
    fake_hub,
    incident_count,
    overview_at,
)

from tracker.display import hub

PAGES = ["map", "countries", "events", "actors"]


def page_at(url_path: str, **address: str) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=30)
    for key, value in address.items():
        at.query_params[key] = value
    at._page_hash = calc_hash(url_path)
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def captions(at: AppTest) -> list[str]:
    return [caption.value for caption in at.main.caption]


def reset_button(at: AppTest):
    return at.sidebar.button(key="reset_filters")


@pytest.mark.parametrize("page", PAGES)
def test_a_page_with_no_filter_says_so_and_gives_the_date_of_the_data(
    sample_data_dir, page
):
    at = page_at(page)

    assert captions(at)[:2] == ["No filter: all incidents", "Data of 2026-11-26"]
    assert reset_button(at).disabled


def test_the_overview_says_no_filter_and_leaves_the_date_to_its_footer(sample_data_dir):
    at = overview_at()

    assert captions(at)[0] == "No filter: all incidents"
    assert not [text for text in captions(at) if text.startswith("Data of ")]


@pytest.mark.parametrize("page", ["overview", *PAGES])
def test_a_filter_gives_the_count_of_the_overview_with_and_without_it_and_the_reset_goes_back(
    sample_data_dir, page
):
    total = incident_count(overview_at())
    shown = incident_count(overview_at(domains="sabotage"))
    assert shown < total

    at = (
        overview_at(domains="sabotage")
        if page == "overview"
        else page_at(page, domains="sabotage")
    )
    expected = f"Filters on: {shown:,} of {total:,} incidents"

    assert not reset_button(at).disabled
    assert captions(at)[0] == expected

    reset_button(at).click().run()
    assert captions(at)[0] == "No filter: all incidents"
    assert reset_button(at).disabled


def test_the_country_chosen_on_the_countries_page_does_not_change_the_count(
    sample_data_dir,
):
    total = incident_count(overview_at())
    shown = incident_count(overview_at(domains="sabotage"))

    at = page_at("countries", domains="sabotage", country="DE")

    assert captions(at)[0] == f"Filters on: {shown:,} of {total:,} incidents"


def test_a_search_with_no_match_on_the_incidents_page_counts_zero_incidents(
    sample_data_dir,
):
    at = page_at("events")
    at.text_input(key="search").set_value("zzzzqq").run()

    total = incident_count(overview_at())
    assert captions(at)[0] == f"Filters on: 0 of {total:,} incidents"
    assert not reset_button(at).disabled


@pytest.mark.parametrize("page", PAGES)
def test_a_revision_with_no_date_draws_no_date_line(sample_data_dir, monkeypatch, page):
    fetch = hub.fetch

    def undated(revision):
        path, commit, _ = fetch(revision)
        return path, commit, ""

    monkeypatch.setattr(hub, "fetch", undated)
    at = page_at(page)

    assert captions(at)[0] == "No filter: all incidents"
    assert not [text for text in captions(at) if text.startswith("Data of")]


def line_reset(at: AppTest) -> list:
    return [button for button in at.main.button if button.key == "line_reset_filters"]


@pytest.mark.parametrize("page", ["overview", *PAGES])
def test_a_filter_shows_the_reset_next_to_the_line_and_a_click_removes_both(
    sample_data_dir, page
):
    at = (
        overview_at(domains="sabotage")
        if page == "overview"
        else page_at(page, domains="sabotage")
    )

    assert len(line_reset(at)) == 1
    assert not reset_button(at).disabled

    line_reset(at)[0].click().run()

    assert not at.exception
    assert captions(at)[0] == "No filter: all incidents"
    assert reset_button(at).disabled
    assert line_reset(at) == []


@pytest.mark.parametrize("page", ["overview", *PAGES])
def test_a_page_with_no_filter_has_no_reset_next_to_the_line(sample_data_dir, page):
    at = overview_at() if page == "overview" else page_at(page)

    assert line_reset(at) == []


def test_the_incidents_page_with_a_search_draws_the_reset_once_and_a_click_empties_the_search(
    sample_data_dir,
):
    at = page_at("events", search="zzzzqq")

    assert len(line_reset(at)) == 1
    assert at.text_input(key="search").value == "zzzzqq"

    line_reset(at)[0].click().run()

    assert not at.exception
    assert at.text_input(key="search").value == ""
    assert line_reset(at) == []


def test_the_countries_page_with_only_a_country_chosen_shows_the_reset_and_a_click_gives_back_the_default(
    sample_data_dir,
):
    default = page_at("countries").selectbox(key="country").value
    other = "FR" if default != "FR" else "DE"
    at = page_at("countries", country=other)

    assert at.selectbox(key="country").value == other
    assert len(line_reset(at)) == 1

    line_reset(at)[0].click().run()

    assert at.selectbox(key="country").value == default
    assert line_reset(at) == []
