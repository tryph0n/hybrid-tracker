"""The Plotly config of each chart: the page language, from the module of formats.

The marks and names come from `tracker.display.formats` (tested in `test_formats.py`).
These tests check the config for each language and that every chart call of the app
takes it.
"""

import json

import plotly.io as pio
import pytest
from plotly.offline import get_plotlyjs
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    clear_streamlit_cache,
    fake_hub,
    open_page,
    run_app,
)

from tracker.display import i18n
from tracker.display.charts import PLOTLY_TEXTS, chart_config

NNBSP = "\u202f"
ENGLISH = {"scrollZoom": False}
PAGES = ["", "map", "countries", "actors", "data"]


def test_an_english_page_keeps_the_config_with_no_locale(language):
    language("en")
    assert chart_config() == ENGLISH


def test_a_french_page_gets_the_names_and_marks_of_french_from_sunday(language):
    language("fr")
    config = chart_config()
    fmt = config["locales"]["fr"]["format"]
    assert config["locale"] == "fr"
    assert config["scrollZoom"] is False
    assert fmt["days"][:2] == ["dimanche", "lundi"]
    assert fmt["shortDays"][:2] == ["dim.", "lun."]
    assert fmt["months"][:2] == ["janvier", "février"]
    assert fmt["shortMonths"][:2] == ["janv.", "févr."]
    assert (fmt["decimal"], fmt["thousands"]) == (",", NNBSP)


def test_a_french_page_gives_plotly_a_french_text_for_each_key_it_shows(
    real_french_catalogue, language
):
    language("fr")
    dictionary = chart_config()["locales"]["fr"]["dictionary"]
    assert dictionary.keys() == PLOTLY_TEXTS.keys()
    for key, text in dictionary.items():
        assert text != key, key
        assert "'" not in text, key


def test_each_key_of_the_dictionary_is_the_english_text_in_the_plotly_file(language):
    language("en")
    plotly_js = get_plotlyjs()
    for key, text in PLOTLY_TEXTS.items():
        assert str(text) == key
        assert f'"{key}"' in plotly_js, key


def test_each_call_gives_a_new_dict_so_a_page_cannot_change_the_next(language):
    language("fr")
    chart_config()["locales"]["fr"]["format"]["decimal"] = "x"
    assert chart_config()["locales"]["fr"]["format"]["decimal"] == ","


def charts_of_each_page(lang):
    found = []
    for path in PAGES:
        at = run_app(lang)
        if lang:
            i18n.set_language_provider(lambda: lang)
        if path:
            open_page(at, path)
        found += [(path, c.proto.spec, c.proto.config) for c in at.get("plotly_chart")]
    return found


@pytest.mark.parametrize(
    ("lang", "locale"), [("en", None), ("fr", "fr")], ids=["en", "fr"]
)
def test_every_chart_of_the_app_takes_the_config_of_the_page_language(
    sample_data_dir, marked_french_catalogue, language, lang, locale
):
    found = charts_of_each_page(lang)
    assert len(found) >= 9
    for path, spec, config in found:
        assert json.loads(config).get("locale") == locale, path
        assert pio.from_json(spec).layout.separators is None
