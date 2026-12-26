"""The address bar and the language of the page, as a real browser shows them."""

import re

import pytest
from playwright.sync_api import Page, expect

SETTLE_MS = 30_000
"""The wait for a filter or language change to reach the address and the page."""

PERIOD = "30d"
PERIOD_LABEL = "Last 30 days"
DEFAULT_PERIOD_LABEL = "All time"


def period_box(page: Page):
    return page.get_by_role("combobox", name="Period")


def choose_period(page: Page, label: str) -> None:
    period_box(page).click()
    page.get_by_role("option", name=label, exact=True).click()


def search_of(page: Page) -> dict[str, str]:
    """Return the parameters of the address bar of the page, by name."""
    return dict(
        pair.split("=", 1)
        for pair in page.evaluate("location.search").lstrip("?").split("&")
        if pair
    )


def test_a_filter_change_writes_to_the_address_and_the_default_removes_it(open_page):
    with open_page(name="address-filter-change") as page:
        assert "period" not in search_of(page)
        expect(period_box(page)).to_have_value(DEFAULT_PERIOD_LABEL)

        choose_period(page, PERIOD_LABEL)
        expect(page).to_have_url(
            re.compile(rf"[?&]period={PERIOD}(&|$)"), timeout=SETTLE_MS
        )
        expect(period_box(page)).to_have_value(PERIOD_LABEL)

        choose_period(page, DEFAULT_PERIOD_LABEL)
        expect(period_box(page)).to_have_value(DEFAULT_PERIOD_LABEL, timeout=SETTLE_MS)
        expect(page).not_to_have_url(re.compile(r"[?&]period="), timeout=SETTLE_MS)
        assert search_of(page) == {}


def test_a_url_with_filters_restores_the_view(open_page):
    with open_page(
        query=f"period={PERIOD}&domains=air", name="address-restore"
    ) as page:
        expect(period_box(page)).to_have_value(PERIOD_LABEL)
        domains = page.locator(".st-key-domains")
        expect(domains).to_contain_text("Air")
        expect(domains).not_to_contain_text("Sabotage")
        assert search_of(page) == {"period": PERIOD, "domains": "air"}
        expect(
            page.get_by_test_id("stSidebar").get_by_role("button", name="Reset filters")
        ).to_be_enabled()


def test_lang_fr_in_the_address_shows_french(open_page):
    with open_page(query="lang=fr", name="lang-fr-address") as page:
        expect(page.get_by_role("heading", name="Filtres")).to_be_visible()
        expect(page.get_by_role("heading", name="Filters")).to_have_count(0)


def test_the_switch_chooses_french_and_writes_it_to_the_address(open_page):
    with open_page(name="lang-switch", locale="en-US") as page:
        expect(page.get_by_role("heading", name="Filters")).to_be_visible()
        assert "lang" not in search_of(page)

        page.get_by_role("radio", name="Français").click()

        expect(page.get_by_role("heading", name="Filtres")).to_be_visible(
            timeout=SETTLE_MS
        )
        expect(page).to_have_url(re.compile(r"[?&]lang=fr(&|$)"), timeout=SETTLE_MS)
        expect(page.get_by_role("heading", name="Filters")).to_have_count(0)


def test_a_french_browser_opens_the_french_page(open_page):
    with open_page(name="lang-browser-fr", locale="fr-FR") as page:
        assert "lang" not in search_of(page)
        expect(page.get_by_role("heading", name="Filtres")).to_be_visible()
        expect(page.get_by_role("heading", name="Filters")).to_have_count(0)


@pytest.mark.parametrize("language", ["en", "fr"])
def test_the_document_language_follows_the_page(open_page, language):
    with open_page(query=f"lang={language}", name=f"html-lang-{language}") as page:
        expect(page.locator("html")).to_have_attribute(
            "lang", language, timeout=SETTLE_MS
        )
