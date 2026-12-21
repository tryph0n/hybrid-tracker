"""The Reset filters button of the sidebar, run headless with AppTest, on the sample data."""

import pytest
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    clear_streamlit_cache,
    events_at,
    fake_hub,
    open_page,
    run_app,
)
from test_app_countries import countries_at

BUTTON_KEY = "reset_filters"
FILTER_KEYS = [
    "period",
    "sources",
    "domains",
    "categories",
    "actors",
    "attributions",
    "statuses",
    "countries",
]
FAR_FROM_DEFAULT = {
    "period": "90d",
    "sources": "leiden",
    "domains": "cyber",
    "categories": "intrusion",
    "actors": "RU",
    "attributions": "none",
    "statuses": "dismissed",
    "countries": "BE",
}


def button(at: AppTest):
    return at.sidebar.button(key=BUTTON_KEY)


def start_view(at: AppTest) -> tuple:
    """The filters and the query of the view state, as the pages read them."""
    view = at.session_state["view"]
    return view.filters, view.query


def test_the_button_is_after_the_header_before_the_period_and_disabled_on_a_new_session(
    sample_data_dir,
):
    at = run_app()

    header, slot, period = list(at.sidebar.children.values())[:3]
    assert (header.type, header.value) == ("header", "Filters")
    assert [b.label for b in slot.button] == ["Reset filters"]
    assert (period.type, period.label) == ("selectbox", "Period")
    assert button(at).disabled


@pytest.mark.parametrize(
    "start",
    [
        pytest.param(lambda: events_at(), id="events"),
        pytest.param(
            lambda: events_at(country="FR"), id="events with a country in the address"
        ),
        pytest.param(lambda: countries_at(), id="countries"),
        pytest.param(
            lambda: events_at(where="bogus"), id="events with an unknown place"
        ),
        pytest.param(
            lambda: countries_at(country="ZZ"), id="countries with an unknown country"
        ),
        pytest.param(
            lambda: events_at(search="   "), id="events with a search of spaces"
        ),
    ],
)
def test_the_button_is_disabled_when_the_page_shows_its_defaults(
    sample_data_dir, start
):
    assert button(start()).disabled


def test_the_button_stays_disabled_on_the_countries_page_after_the_page_wrote_its_country(
    sample_data_dir,
):
    at = countries_at()
    at.run()

    assert at.query_params["country"]
    assert button(at).disabled


def test_one_click_sets_back_every_filter_and_the_place_and_keeps_the_other_parameters(
    sample_data_dir,
):
    at = events_at(**FAR_FROM_DEFAULT, lang="fr", utm_source="x", where="none")
    assert not button(at).disabled
    for key, value in FAR_FROM_DEFAULT.items():
        assert at.session_state[key] == [value] or at.session_state[key] == value

    button(at).click().run()

    assert not at.exception, [error.value for error in at.exception]
    assert at.selectbox(key="period").value == "all"
    new_session = run_app()
    assert at.selectbox(key="period").value == new_session.selectbox(key="period").value
    for key in FILTER_KEYS[1:]:
        assert at.multiselect(key=key).value == new_session.multiselect(key=key).value
    assert at.segmented_control(key="where").value == "all"
    assert at.text_input(key="search").value == ""
    assert dict(at.query_params) == {"lang": "fr", "utm_source": "x", "where": "all"}
    assert start_view(at) == start_view(events_at(lang="fr", utm_source="x"))
    assert button(at).disabled


def test_a_place_link_with_no_filter_enables_the_button_on_its_first_view_and_one_click_shows_all(
    sample_data_dir,
):
    at = events_at(where="country")
    assert not button(at).disabled

    button(at).click().run()

    assert at.segmented_control(key="where").value == "all"
    assert at.query_params["where"] == "all"
    assert button(at).disabled


def test_a_search_that_matches_nothing_enables_the_button_and_one_click_lists_the_incidents(
    sample_data_dir,
):
    at = events_at(search="no incident has this text")
    assert [i.value for i in at.info] == [
        "No event matches this search and this place."
    ]
    assert not button(at).disabled

    button(at).click().run()

    assert at.text_input(key="search").value == ""
    assert "search" not in at.query_params
    assert not at.info
    assert len(at.dataframe[0].value) == 18
    assert button(at).disabled


def test_a_place_set_on_the_events_page_enables_the_button_elsewhere_and_a_click_resets_the_next_visit(
    sample_data_dir,
):
    at = events_at(where="located", search="a")
    open_page(at, "overview")
    assert not button(at).disabled

    button(at).click().run()
    open_page(at, "events")

    assert at.segmented_control(key="where").value == "all"
    assert at.text_input(key="search").value == ""
    assert button(at).disabled


def test_a_place_link_followed_after_a_reset_on_the_overview_opens_its_own_place(
    sample_data_dir,
):
    at = events_at(where="none")
    open_page(at, "overview")
    button(at).click().run()

    at.query_params.clear()
    at.query_params["where"] = "none"
    at._page_hash = calc_hash("events")
    at.run()

    assert at.segmented_control(key="where").value == "none"


def test_a_country_picked_enables_the_button_and_one_click_gives_back_the_default_country(
    sample_data_dir,
):
    at = countries_at()
    default = at.selectbox(key="country").value
    assert default != "FR"
    at.selectbox(key="country").select("FR").run()
    assert at.session_state["country_chosen"] == "FR"
    assert not button(at).disabled

    button(at).click().run()

    assert at.selectbox(key="country").value == default
    assert "country_chosen" not in at.session_state
    assert at.query_params["country"] == default
    assert button(at).disabled

    open_page(at, "overview")
    at.multiselect(key="countries").set_value(["BE"]).run()
    open_page(at, "countries")
    assert at.selectbox(key="country").value == "BE"


def test_a_country_in_the_address_enables_the_button_on_its_first_view(sample_data_dir):
    assert not button(countries_at(country="FR")).disabled


def test_a_search_typed_on_the_events_page_sets_the_button_on_the_same_run(
    sample_data_dir,
):
    at = events_at()
    at.text_input(key="search").set_value("x").run()
    assert not button(at).disabled
    at.text_input(key="search").set_value("  ").run()
    assert button(at).disabled


def test_reset_leaves_the_sort_of_the_ranking_and_the_sort_alone_keeps_the_button_disabled(
    sample_data_dir,
):
    at = countries_at(sources="leiden")
    at.segmented_control(key="ranking_sort").set_value("rate").run()

    button(at).click().run()

    assert at.segmented_control(key="ranking_sort").value == "rate"
    assert button(at).disabled
