"""The design values that the app, the front page and the preview read from `.streamlit/config.toml`."""

import json
import tomllib

import pytest
from colour_helpers import config_colours
from streamlit.testing.v1 import AppTest

from tracker.display import design
from tracker.display.design import page_theme, shared_design, theme_colours
from tracker.paths import STREAMLIT_CONFIG

CONFIG = tomllib.loads(STREAMLIT_CONFIG.read_text(encoding="utf-8"))["theme"]


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_colours_of_a_theme_and_its_chart_theme_are_those_of_the_config(dark):
    section = CONFIG["dark" if dark else "light"]
    assert theme_colours(dark) == design.ThemeColours(
        page=section["backgroundColor"],
        widget=section["secondaryBackgroundColor"],
        sidebar=section["sidebar"]["backgroundColor"],
        text=section["textColor"],
        border=section["borderColor"],
        primary=section["primaryColor"],
        link=section["linkColor"],
    )
    theme = page_theme(dark)
    assert (theme.surface, theme.ink, theme.border, theme.dark) == (
        section["backgroundColor"],
        section["textColor"],
        section["borderColor"],
        dark,
    )


def test_the_shared_values_are_those_of_the_config():
    shared = shared_design()

    assert shared.font == CONFIG["font"]
    assert shared.heading_font == CONFIG["headingFont"]
    assert shared.heading_sizes == tuple(CONFIG["headingFontSizes"])
    assert shared.metric_value_size == CONFIG["metricValueFontSize"]
    assert [(f.family, f.url, f.weight, f.style) for f in shared.font_faces] == [
        (f["family"], f["url"], f["weight"], f["style"]) for f in CONFIG["fontFaces"]
    ]


def config_without(section, key):
    """The text of a config that has every key that the reader reads, except `key` of `section`."""
    full = {
        "theme": {
            "font": "F",
            "headingFont": "F",
            "headingFontSizes": ["1rem"],
            "metricValueFontSize": "1rem",
            "fontFaces": [{"family": "F", "url": "u", "weight": "1", "style": "n"}],
            **{
                mode: {
                    **{
                        k: "#112233"
                        for k in (
                            "backgroundColor",
                            "secondaryBackgroundColor",
                            "textColor",
                            "borderColor",
                            "primaryColor",
                            "linkColor",
                        )
                    },
                    "sidebar": {"backgroundColor": "#112233"},
                }
                for mode in ("light", "dark")
            },
        }
    }
    target = full
    for part in section.split("."):
        target = target[part]
    if isinstance(target, list):
        target = target[0]
    del target[key]
    return full


def to_toml(value, path=()):
    lines = []
    scalars = {
        k: v
        for k, v in value.items()
        if not isinstance(v, dict | list) or k == "headingFontSizes"
    }
    tables = {k: v for k, v in value.items() if k not in scalars}
    if path:
        lines.append(f"[{'.'.join(path)}]")
    lines += [f"{k} = {json.dumps(v)}" for k, v in scalars.items()]
    for k, v in tables.items():
        if isinstance(v, list):
            for item in v:
                lines.append(f"[[{'.'.join((*path, k))}]]")
                lines += [f"{a} = {json.dumps(b)}" for a, b in item.items()]
        else:
            lines.append(to_toml(v, (*path, k)))
    return "\n".join(lines)


CASES = [
    ("theme.light", "backgroundColor", True),
    ("theme.dark", "primaryColor", True),
    ("theme.light.sidebar", "backgroundColor", True),
    ("theme", "font", False),
    ("theme", "metricValueFontSize", False),
    ("theme.fontFaces", "url", False),
]


@pytest.mark.parametrize(("section", "key", "by_theme"), CASES)
def test_a_missing_key_raises_an_error_that_names_the_key_and_the_section(
    tmp_path, monkeypatch, section, key, by_theme
):
    config = tmp_path / "config.toml"
    config.write_text(to_toml(config_without(section, key)))
    monkeypatch.setattr(design, "STREAMLIT_CONFIG", config)
    read = (lambda: theme_colours("dark" in section)) if by_theme else shared_design

    with pytest.raises(KeyError, match=rf"\[{section}\] has no value for {key}"):
        read()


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
