"""The page colours that the app, the front page and the preview read from `.streamlit/config.toml`."""

import json

import pytest
from colour_helpers import config_colours
from streamlit.testing.v1 import AppTest

from app import blocks
from tracker.display import page_colours as module
from tracker.display.page_colours import page_colours, page_theme


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_page_colours_are_those_of_the_theme_in_the_config(dark):
    colours = config_colours(dark)
    assert page_colours(dark) == (
        colours["backgroundColor"],
        colours["textColor"],
        colours["borderColor"],
    )


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_two_themes_built_from_the_same_options_are_equal_and_hash_alike(dark):
    first, second = page_theme(dark), blocks.chart_theme(dark)
    assert first == second
    assert hash(first) == hash(second)
    assert first.dark is dark


@pytest.mark.parametrize("missing", module.KEYS)
@pytest.mark.parametrize("name", ["light", "dark"])
def test_a_missing_colour_raises_an_error_that_names_the_key(
    tmp_path, monkeypatch, name, missing
):
    keys = {key: "#112233" for key in module.KEYS if key != missing}
    lines = "\n".join(f'{key} = "{value}"' for key, value in keys.items())
    config = tmp_path / "config.toml"
    config.write_text(f"[theme.light]\n{lines}\n[theme.dark]\n{lines}\n")
    monkeypatch.setattr(module, "STREAMLIT_CONFIG", config)
    with pytest.raises(KeyError, match=missing):
        page_colours(name == "dark")


def session_colours():
    import streamlit as st

    from app.blocks import session_theme

    theme = session_theme()
    st.write([theme.dark, theme.surface, theme.ink, theme.border])


@pytest.mark.parametrize(
    ("theme", "dark"), [("dark", True), ("light", False), (None, False)]
)
def test_the_theme_of_the_session_gives_the_colours_of_its_theme_and_no_theme_is_light(
    theme, dark
):
    at = AppTest.from_function(session_colours)
    if theme is not None:
        at.context["theme"] = theme
    at.run()
    colours = config_colours(dark)
    assert not at.exception
    assert json.loads(at.json[0].value) == [
        dark,
        colours["backgroundColor"],
        colours["textColor"],
        colours["borderColor"],
    ]
