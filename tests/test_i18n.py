"""The gettext function of the core: language read at each call, English fallback, plural, lazy form."""

import pytest
from babel.messages.catalog import Catalog
from babel.messages.mofile import write_mo
from conftest import REAL_LOCALES, compile_catalogue

from tracker.display import i18n


@pytest.fixture
def french_catalogue(tmp_path, monkeypatch):
    """A French catalogue compiled to a .mo file in a temporary locale folder."""
    catalog = Catalog(locale="fr")
    catalog.add("Geography", "Geographie")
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
    assert i18n.gettext("Geography") == "Geographie"
    assert i18n.gettext("Hello %(name)s", name="Ada") == "Bonjour Ada"
    assert i18n.ngettext("%(count)d event", "%(count)d events", 0) == "0 evenement"
    assert i18n.ngettext("%(count)d event", "%(count)d events", 2) == "2 evenements"
    language("en")
    assert i18n.gettext("Geography") == "Geography"
    assert i18n.gettext("Hello %(name)s", name="Ada") == "Hello Ada"


def test_language_with_no_compiled_catalogue_gives_english(
    tmp_path, monkeypatch, language
):
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    language("fr")
    assert i18n.gettext("Geography") == "Geography"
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
    constant = i18n.lazy_gettext("Geography")
    language("en")
    assert str(constant) == "Geography"
    language("fr")
    assert str(constant) == "Geographie"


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
        assert i18n.gettext("Geography") == "Geographie"
        with i18n.language_of("en"):
            assert i18n.gettext("Geography") == "Geography"
        assert i18n.gettext("Geography") == "Geographie"
    assert i18n.gettext("Geography") == "Geography"
    language("fr")
    assert i18n.gettext("Geography") == "Geographie"


def test_a_language_set_for_a_block_that_raises_ends_with_the_block(
    french_catalogue, language
):
    language("en")

    with pytest.raises(ValueError), i18n.language_of("fr"):
        raise ValueError("body failed")

    assert i18n.gettext("Geography") == "Geography"


def test_a_test_reads_the_template_and_no_french_catalogue_unless_it_asks_for_one():
    assert i18n.LOCALES != REAL_LOCALES
    assert (i18n.LOCALES / "messages.pot").exists()
    assert not (i18n.LOCALES / "fr").exists()


def test_the_compile_of_a_catalogue_leaves_out_a_fuzzy_entry(tmp_path, language):
    po_file = tmp_path / "po" / "fr" / "LC_MESSAGES" / "messages.po"
    po_file.parent.mkdir(parents=True)
    po_file.write_text(
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        'msgid "Geography"\nmsgstr "Geographie"\n\n'
        '#, fuzzy\nmsgid "Sources"\nmsgstr "Sources vieilles"\n'
    )
    compile_catalogue(po_file, tmp_path / "out")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(i18n, "LOCALES", tmp_path / "out")
        language("fr")
        assert i18n.gettext("Geography") == "Geographie"
        assert i18n.gettext("Sources") == "Sources"


def test_the_real_french_catalogue_compiles_for_the_test(
    real_french_catalogue, language
):
    language("fr")
    assert (real_french_catalogue / "fr" / "LC_MESSAGES" / "messages.mo").exists()
    assert i18n.gettext("Geography") != "Geography"
