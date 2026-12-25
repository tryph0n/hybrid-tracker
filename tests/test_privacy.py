"""The "Data and privacy" text: one structure that renders as HTML and as Markdown."""

import re

import pytest

from tracker.addresses import PRIVACY_CONTACT, PRIVACY_CONTROLLER
from tracker.display import i18n, privacy
from tracker.display.pages import THEME_KEY

PARAGRAPHS = [
    item for section in privacy.privacy_sections() for item in section.paragraphs
]


@pytest.mark.parametrize("item", PARAGRAPHS, ids=lambda item: item.text[:30])
def test_a_paragraph_gives_a_link_for_each_mark_and_uses_each_link_in_both_renderings(
    item,
):
    marks = set(re.findall(r"\{(\w+)\}", item.text))
    rendered_html = privacy.paragraph_html(item)
    rendered_markdown = privacy.paragraph_markdown(item)

    assert marks == set(item.links)
    assert all(
        f'<a href="{link.url}">' in rendered_html for link in item.links.values()
    )
    assert all(f"]({link.url})" in rendered_markdown for link in item.links.values())
    assert "{" not in rendered_html + rendered_markdown


def test_the_text_names_the_controller_and_the_contact_and_dates_its_sources():
    html_text = "".join(privacy.paragraph_html(item) for item in PARAGRAPHS)

    assert f">{PRIVACY_CONTROLLER}</a>" in html_text
    assert f'<a href="mailto:{PRIVACY_CONTACT}">{PRIVACY_CONTACT}</a>' in html_text
    assert "were read on 25 December 2026." in html_text


def test_the_text_names_the_key_of_the_theme_script_and_no_longer_says_the_front_page_stores_nothing():
    html_text = "".join(privacy.paragraph_html(item) for item in PARAGRAPHS)

    assert f"under the key {THEME_KEY}." in html_text
    assert "The front page stores nothing on your device." not in html_text


def test_the_real_french_text_gives_the_read_date_in_words(real_french_catalogue):
    with i18n.language_of("fr"):
        french = privacy.privacy_sections()

    assert "lues le 25 décembre 2026." in french[-1].paragraphs[0].text


def test_the_real_french_text_has_no_english_title_or_paragraph(
    real_french_catalogue,
):
    with i18n.language_of("en"):
        english = privacy.privacy_sections()
    with i18n.language_of("fr"):
        french = privacy.privacy_sections()
    english_texts = {section.title for section in english} | {
        item.text for section in english for item in section.paragraphs
    }
    french_paragraphs = [item for section in french for item in section.paragraphs]

    assert [
        text
        for text in [section.title for section in french]
        + [item.text for item in french_paragraphs]
        if text in english_texts
    ] == []
