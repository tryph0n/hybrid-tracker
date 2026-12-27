"""The links of the Actors page that a page load does not show."""

import pytest
from checks import cut_text_faults
from conftest import LANGUAGES
from playwright.sync_api import expect


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_link_of_each_state_shows_whole_on_a_phone(open_page, language):
    name = f"actors-{language}-each-state-phone"
    with open_page("actors", f"lang={language}", name=name, width="phone") as page:
        expanders = page.locator('[class*="st-key-actor_"] [data-testid="stExpander"]')
        closed = expanders.locator("details:not([open]) > summary")
        closed.evaluate_all("(titles) => titles.forEach((title) => title.click())")
        links = expanders.locator('[data-testid="stPageLink"]')
        expect(links).to_have_count(expanders.count(), timeout=30_000)

        assert cut_text_faults(page) == []
