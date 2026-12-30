"""The sources that the Data and method page names, against the registry.

A new source needs no change here, as each test reads the registry, unless a text calls
it by another word than its short name: add that word to `OTHER_NAMES`. A new part of
the page needs its line in `texts_by_part`: a test in `test_app.py` draws the page and
fails when a text that names a source is not in it.
"""

import pytest

from app import (
    data_limits,
    data_method_limits,
    data_places,
    data_sources,
    data_steps,
    page_data,
)
from app.data_sections import shown
from app.source_texts import REFERENCE_TEXTS, SOURCE_TEXTS
from tracker.sources import REFERENCES, SOURCES

OTHER_NAMES = {"stanford": ["GNSS interference"]}
"""The words that a text can use for a source in place of its short name."""


def names(source: str) -> list[str]:
    """The words that name a source in the texts of the page."""
    return [SOURCES[source].short_name, *OTHER_NAMES.get(source, [])]


def texts_by_part(listed: list[str]) -> dict[str, list[str]]:
    """The texts of each part of the page that names a source, by where they are written.

    Args:
        listed: The sources of the Sources table, context sources included.
    """
    items = [
        data_limits.LEIDEN_ROWS,
        data_limits.FILTERS_TOTAL,
        *data_limits.ROW_ITEMS,
        *data_limits.TWICE_ITEMS,
        *data_limits.CODING_ITEMS,
        *data_limits.FILTER_ITEMS,
        data_limits.LEFT_OUT_TOTAL,
    ]
    table = data_limits.steps_table(listed)
    return {
        "page_data.context_notes": page_data.context_notes(listed),
        "page_data.rows_help": [page_data.rows_help(listed)],
        "page_data.inclusion_texts": page_data.inclusion_texts(listed),
        "data_steps.steps": data_steps.steps(listed),
        "page_data.count_limits": page_data.count_limits(listed),
        "data_method_limits.limits": data_method_limits.limits(listed),
        "data_limits.steps_table": [
            f"{source}: {step}"
            for source, step in zip(table["Short name"], table["Step"], strict=True)
        ],
        "the items of data_limits": shown(items, listed),
        "data_limits.source_parts": [
            text for part in data_limits.source_parts(listed) for text in part
        ],
        **{
            f"the section {section.anchor}": [section.heading, *section.texts]
            for section in data_sources.sections(listed)
        },
        "data_places.places": data_places.places(listed),
    }


def texts_not_read(drawn: list[str]) -> list[str]:
    """The drawn texts that still name a source without the texts of `texts_by_part`.

    Args:
        drawn: The texts of the page, drawn with every source.
    """
    read = [text for texts in texts_by_part(list(SOURCES)).values() for text in texts]
    found = []
    for text in drawn:
        rest = text
        for known in read:
            rest = rest.replace(known, "")
        if any(name in rest for source in SOURCES for name in names(source)):
            found.append(rest)
    return found


@pytest.mark.parametrize(
    ("texts", "registry"),
    [
        pytest.param(SOURCE_TEXTS, SOURCES, id="SOURCE_TEXTS"),
        pytest.param(REFERENCE_TEXTS, REFERENCES, id="REFERENCE_TEXTS"),
    ],
)
def test_each_entry_of_the_registry_has_the_text_of_its_section(texts, registry):
    assert set(texts) == set(registry), (
        "The table of app/source_texts/__init__.py needs one line for each key of the "
        "registry"
    )


@pytest.mark.parametrize("missing", SOURCES)
def test_no_text_names_a_source_that_has_no_published_rows(missing):
    parts = texts_by_part([source for source in SOURCES if source != missing])

    named = {
        part: found
        for part, texts in parts.items()
        if (found := [t for t in texts if any(name in t for name in names(missing))])
    }
    assert f"the section {missing}" not in parts
    assert named == {}, (
        f"{missing} has no published rows and these parts name it: each of these texts "
        f'needs the key "{missing}"'
    )
