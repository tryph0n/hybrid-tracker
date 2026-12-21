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
    if page == "countries":
        assert captions(at)[0].startswith("Filters on: ")
        assert captions(at)[0].endswith(f" of {total:,} incidents")
        in_germany = incident_count(overview_at(countries="DE"))
        assert 0 < in_germany < total
        chosen = page_at(page, country="DE")
        assert (
            captions(chosen)[0] == f"Filters on: {in_germany:,} of {total:,} incidents"
        )
    else:
        assert captions(at)[0] == expected

    reset_button(at).click().run()
    assert captions(at)[0] == "No filter: all incidents"
    assert reset_button(at).disabled


def test_a_search_with_no_match_on_the_events_page_counts_zero_incidents(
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
