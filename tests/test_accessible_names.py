"""The accessible names (`alt`) of the charts and tables of the app."""

import ast

import pytest
from conftest import ROOT
from figure_helpers import POINTS_MAP, points_map_data
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    BROGEL_TITLE,
    choose,
    clear_streamlit_cache,
    fake_hub,
    fetch_dated,
    incident_table,
    link_incidents,
    open_page,
    run_app,
)
from test_app_actors import (  # noqa: F401  (the fixture of the Actors tests)
    actors_at,
    toggle,
    two_more_states,
)

from tracker.display.labels import ATTRIBUTION_LABELS

NAMED_CALLS = {"plotly_chart", "draw_points_map", "dataframe", "table", "data_table"}
"""The calls that draw a chart or a table, which `alt` names: those of Streamlit and of the app."""


def calls_without_name(source: str, path: str) -> list[str]:
    """List `<path>:<line>` of each chart or table call that gives no `alt` text.

    A call has no name when it has no `alt` argument, or when the argument is
    the literal None or an empty string.

    Args:
        source: The Python source to read.
        path: The path to print before the line number.
    """
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
        if name not in NAMED_CALLS:
            continue
        alt = [k.value for k in node.keywords if k.arg == "alt"]
        empty = (
            alt
            and isinstance(alt[0], ast.Constant)
            and not str(alt[0].value or "").strip()
        )
        if not alt or empty:
            found.append(f"{path}:{node.lineno}")
    return found


def test_each_chart_and_table_call_of_the_app_has_a_name():
    unnamed = [
        problem
        for path in sorted((ROOT / "src" / "app").rglob("*.py"))
        for problem in calls_without_name(
            path.read_text(encoding="utf-8"), path.relative_to(ROOT).as_posix()
        )
    ]

    assert unnamed == [], "no alt on: " + ", ".join(unnamed)


@pytest.mark.parametrize(
    "call",
    [
        "st.plotly_chart(figure)",
        "draw_points_map(figure, config=config)",
        "data_table(frame, hide_index=True)",
        "column.table(frame)",
        "st.dataframe(frame, alt=None)",
        'st.table(frame, alt="")',
        'st.table(frame, alt=" ")',
    ],
)
def test_a_call_with_no_name_is_found_with_its_line(call):
    assert calls_without_name(f"x = 1\n{call}\n", "page.py") == ["page.py:2"]


def test_a_named_call_and_another_call_are_not_found():
    source = 'st.plotly_chart(f, alt=text)\nst.table(t, alt="A table")\nst.write(x)\n'

    assert calls_without_name(source, "page.py") == []


def names_of(at) -> list[str]:
    """The name of each chart and table of the page: the points map, the charts, the tables."""
    elements = [*at.get("plotly_chart"), *at.dataframe, *at.table]
    points = [points_map_data(at)["alt"]] if at.get(POINTS_MAP) else []
    return points + [e.proto.alt for e in elements]


def test_each_chart_and_table_of_a_chosen_incident_has_a_name_and_each_source_block_names_its_source(
    sample_data_dir,
):
    link_incidents()
    at = open_page(run_app(), "events")
    position = list(incident_table(at)["title"]).index(BROGEL_TITLE)

    choose(at, position)

    assert [n for n in names_of(at) if not n.strip()] == []
    blocks = [t for t in at.table if "Source" in t.value.index]
    assert [b.proto.alt for b in blocks] == [
        "Fields that EODI records for the chosen incident",
        "Fields that Leiden records for the chosen incident",
    ]
    assert (
        "All the fields of the chosen incident, one column for each source"
        in names_of(at)
    )


@pytest.mark.usefixtures("two_more_states")
def test_no_two_names_of_the_actors_page_with_every_expander_open_and_every_switch_on_are_equal():
    at = actors_at()
    for key in ("actor_CN", "actor_UA", "actor_none"):
        toggle(at, key, True)
    for switch in at.toggle:
        switch.set_value(True)
    at.run()
    assert len(at.toggle) == 5

    names = names_of(at)

    assert [n for n in names if not n.strip()] == []
    assert len(set(names)) == len(names)
    assert any(n.endswith("China, Claimed by a group") for n in names)
    assert any(n.endswith(f"Ukraine, {ATTRIBUTION_LABELS['assessed']}") for n in names)
    assert (
        "Bar chart of the incidents per month, by domain: "
        "Russian Federation, Attributed by an authority"
    ) in names
    assert "Bar chart of the incidents per domain: No state named" in names
    assert (
        "Incidents per country affected, by domain: "
        "Russian Federation, Attributed by an authority"
    ) in names


@pytest.mark.parametrize("page", ["overview", "countries"])
def test_no_two_names_of_a_page_with_its_table_expanders_open_are_equal(
    sample_data_dir, page
):
    at = open_page(run_app(), page)
    toggle(at, "table_timeline", True)
    toggle(at, "table_domains", True)

    names = names_of(at)

    assert [n for n in names if not n.strip()] == []
    assert len(set(names)) == len(names)
    assert len([n for n in names if n.startswith("Incidents per ")]) == 2
