"""Each page of the built app, in each language, theme and width."""

import pytest
from conftest import LANGUAGES, THEMES, WIDTHS
from pages import page_paths


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("path", page_paths(), ids=lambda path: path or "overview")
def test_the_page_is_whole(open_page, path, language, theme, width):
    name = f"{path or 'overview'}-{language}-{theme}-{width}"

    with open_page(path, f"lang={language}", name=name, theme=theme, width=width):
        pass
