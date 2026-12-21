"""The gettext function of the core: language read at each call, English fallback, plural, lazy form."""

import pytest
from babel.messages.catalog import Catalog
from babel.messages.mofile import write_mo

from tracker.display import i18n


@pytest.fixture
def french_catalogue(tmp_path, monkeypatch):
    """A French catalogue compiled to a .mo file in a temporary locale folder."""
    catalog = Catalog(locale="fr")
    catalog.add("Events", "Evenements")
    catalog.add(
        ("%(count)d event", "%(count)d events"),
        ("%(count)d evenement", "%(count)d de evenements", "%(count)d evenements"),
    )
    catalog.add("Hello %(name)s", "Bonjour %(name)s")
    folder = tmp_path / "fr" / "LC_MESSAGES"
    folder.mkdir(parents=True)
    with (folder / "messages.mo").open("wb") as file:
        write_mo(file, catalog)
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    return tmp_path


def test_text_follows_the_language_of_the_provider_in_one_process(
    french_catalogue, language
):
    language("fr")
    assert i18n.gettext("Events") == "Evenements"
    assert i18n.gettext("Hello %(name)s", name="Ada") == "Bonjour Ada"
    assert i18n.ngettext("%(count)d event", "%(count)d events", 0) == "0 evenement"
    assert i18n.ngettext("%(count)d event", "%(count)d events", 2) == "2 evenements"
    language("en")
    assert i18n.gettext("Events") == "Events"
    assert i18n.gettext("Hello %(name)s", name="Ada") == "Hello Ada"


def test_language_with_no_compiled_catalogue_gives_english(
    tmp_path, monkeypatch, language
):
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    language("fr")
    assert i18n.gettext("Events") == "Events"
    assert i18n.ngettext("%(count)d event", "%(count)d events", 3) == "3 events"


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_empty_text_stays_empty_with_a_compiled_catalogue(
    french_catalogue, language, lang
):
    language(lang)
    assert i18n.gettext("") == ""
    assert str(i18n.lazy_gettext("")) == ""


def test_lazy_string_in_a_constant_follows_the_language_at_the_time_of_use(
    french_catalogue, language
):
    constant = i18n.lazy_gettext("Events")
    language("en")
    assert str(constant) == "Events"
    language("fr")
    assert str(constant) == "Evenements"


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, "0 events"), (1, "1 event"), (2, "2 events")],
)
def test_english_plural(language, count, expected):
    assert i18n.ngettext("%(count)d event", "%(count)d events", count) == expected


def test_a_language_set_for_a_block_wins_over_the_provider_and_ends_with_the_block(
    french_catalogue, language
):
    language("en")

    with i18n.language_of("fr"):
        assert i18n.gettext("Events") == "Evenements"
        with i18n.language_of("en"):
            assert i18n.gettext("Events") == "Events"
        assert i18n.gettext("Events") == "Evenements"
    assert i18n.gettext("Events") == "Events"
    language("fr")
    assert i18n.gettext("Events") == "Evenements"


def test_a_language_set_for_a_block_that_raises_ends_with_the_block(
    french_catalogue, language
):
    language("en")

    with pytest.raises(ValueError), i18n.language_of("fr"):
        raise ValueError("body failed")

    assert i18n.gettext("Events") == "Events"
