"""The Actors page run headless with AppTest, on the sample data with two more states."""

import json

import pandas as pd
import plotly.io as pio
import pytest
from conftest import APP, events_path, missing_actors_table, read_events
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    clear_streamlit_cache,
    drawn_after_the_message,
    fake_hub,
    fetch_dated,
    follow_link,
    follow_page_link,
    incidents_table,
    main_leaves,
    open_page,
    page_column,
    page_leaves,
    page_links,
    page_texts,
    run_app,
)

from tracker.display import hub, i18n, texts
from tracker.display.labels import ATTRIBUTION_LABELS
from tracker.schema import ORIGIN_NOTE

CHART_COUNT_OF_A_LEVEL = 3
"""The timeline, the domain mix and the countries of one level."""

INCIDENTS_NOTE = (
    "The Incidents page filtered on no attribution also lists the incidents that "
    "another row links to a state, so its count can be higher than the count of "
    "No state named."
)


@pytest.fixture
def two_more_states(sample_data_dir):
    """Link one EODI incident to China (claimed) and one to Ukraine (assessed).

    The samples of the open sources name only Russia, so these rows give the
    page three states: Russia with 9 incidents, then China and Ukraine with 1.
    """
    eodi = read_events("eodi")
    for event_id, state, level, by in [
        ("eodi:EODI-2025-00001", "CN", "claimed", "A group"),
        ("eodi:EODI-2025-00042", "UA", "assessed", "Media"),
    ]:
        row = eodi["event_id"] == event_id
        eodi.loc[row, ["actors", "attribution", "attributed_by"]] = [state, level, by]
    eodi.to_csv(events_path("eodi"), index=False)


@pytest.fixture
def origin_only_ukraine(two_more_states):
    """Make the Ukraine row of `two_more_states` name the state only as the origin of a group.

    The words sit inside the text, before a suffix, as the adapters write them.
    """
    eodi = read_events("eodi")
    row = eodi["event_id"] == "eodi:EODI-2025-00042"
    eodi.loc[row, "attributed_by"] = f"Media, {ORIGIN_NOTE}, EODI"
    eodi.to_csv(events_path("eodi"), index=False)


def actors_at(**params: str | list[str]) -> AppTest:
    """A new session that opens the Actors page at an address, as a shared link does."""
    at = AppTest.from_file(str(APP), default_timeout=30)
    at._page_hash = calc_hash("actors")
    for key, value in params.items():
        at.query_params[key] = value
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def states_rows(at: AppTest) -> list[list]:
    """The rows of the table of the states: state, incidents, the three levels and the origin column."""
    (table,) = [t for t in at.dataframe if "official" in t.value.columns]
    return table.value.astype(object).where(table.value.notna(), None).values.tolist()


def labels(at: AppTest) -> list[str]:
    return [box.label for box in at.expander]


def box_of(at: AppTest, key: str):
    (box,) = [b for b in at.expander if b.proto.label and b.key == key]
    return box


def charts_in(box) -> int:
    return len([c for c in box.children.values() if c.type == "plotly_chart"])


def toggle(at: AppTest, key: str, opened: bool) -> AppTest:
    """Open or close an expander through its key, as the Streamlit text says."""
    at.session_state[key] = opened
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def test_the_expanders_are_in_count_order_with_no_state_named_among_them_and_a_closed_one_holds_no_chart(
    two_more_states,
):
    at = actors_at()

    assert labels(at) == [
        "Russian Federation: 9 incidents",
        "No state named: 7 incidents",
        "China: 1 incident",
        "Ukraine: 1 incident",
    ]
    keys = ("actor_RU", "actor_none", "actor_CN", "actor_UA")
    assert [at.session_state[k] for k in keys] == [True, False, False, False]
    assert charts_in(box_of(at, "actor_CN")) == 0
    assert charts_in(box_of(at, "actor_UA")) == 0
    assert charts_in(box_of(at, "actor_none")) == 0
    assert any(m.value == "18 incidents in the selection." for m in at.markdown)


def test_the_open_russia_expander_has_one_row_for_each_level_and_a_line_for_an_empty_level(
    two_more_states,
):
    at = actors_at()
    box = box_of(at, "actor_RU")

    assert charts_in(box) == 2 * CHART_COUNT_OF_A_LEVEL
    levels = [m.value for m in box.markdown]
    assert levels == [
        "**Attributed by an authority**",
        f"**{ATTRIBUTION_LABELS['assessed']}**",
        "**Claimed by a group**",
    ]
    assert [c.value for c in box.caption if c.value == "No incident at this level"] == [
        "No incident at this level"
    ]
    tables = [d.value for d in box.dataframe]
    assert [list(t["by"]) for t in tables] == [
        ["Polish government"],
        ["Leiden University dataset (B. Schuurman)"],
    ]
    assert [list(t["incidents"]) for t in tables] == [[1], [8]]
    assert [
        json.loads(d.proto.columns)["incidents"]["type_config"]["format"]
        for d in box.dataframe
    ] == ["%,d", "%,d"]


def test_opening_an_expander_draws_its_rows_and_closing_it_restores_the_page(
    two_more_states,
):
    at = actors_at()
    first = (len(at.get("plotly_chart")), labels(at), [c.value for c in at.caption])

    toggle(at, "actor_CN", True)

    assert charts_in(box_of(at, "actor_CN")) == CHART_COUNT_OF_A_LEVEL
    assert charts_in(box_of(at, "actor_RU")) == 2 * CHART_COUNT_OF_A_LEVEL
    assert len(at.get("plotly_chart")) == first[0] + CHART_COUNT_OF_A_LEVEL
    assert [d.value["by"].tolist() for d in box_of(at, "actor_CN").dataframe] == [
        ["A group"]
    ]

    toggle(at, "actor_CN", False)

    assert (
        len(at.get("plotly_chart")),
        labels(at),
        [c.value for c in at.caption],
    ) == first


def test_with_no_russia_incident_the_first_expander_is_open(two_more_states):
    at = actors_at(actors=["CN", "UA"])

    assert labels(at)[:2] == ["China: 1 incident", "Ukraine: 1 incident"]
    assert at.session_state["actor_CN"] is True
    assert at.session_state["actor_UA"] is False
    assert charts_in(box_of(at, "actor_CN")) == CHART_COUNT_OF_A_LEVEL
    assert charts_in(box_of(at, "actor_UA")) == 0


def test_with_more_incidents_than_each_state_no_state_named_is_first_and_open_with_its_note(
    two_more_states,
):
    at = actors_at(attributions=["none", "official"])

    assert labels(at)[0].startswith("No state named")
    assert at.session_state["actor_none"] is True
    assert labels(at) == [
        "No state named: 7 incidents",
        "Russian Federation: 1 incident",
    ]
    assert at.session_state["actor_RU"] is False
    assert charts_in(box_of(at, "actor_none")) == CHART_COUNT_OF_A_LEVEL
    assert charts_in(box_of(at, "actor_RU")) == 0
    assert INCIDENTS_NOTE in [c.value for c in box_of(at, "actor_none").caption]
    assert [c.value for c in at.caption].count(INCIDENTS_NOTE) == 1


def test_a_filter_change_that_puts_no_state_named_first_opens_it_and_closes_the_state(
    two_more_states,
):
    at = actors_at()
    assert at.session_state["actor_RU"] is True

    at.multiselect(key="attributions").set_value(["none", "official"]).run()

    assert labels(at)[0].startswith("No state named")
    assert at.session_state["actor_none"] is True
    assert at.session_state["actor_RU"] is False
    assert charts_in(box_of(at, "actor_none")) == CHART_COUNT_OF_A_LEVEL
    assert charts_in(box_of(at, "actor_RU")) == 0


def test_with_one_state_in_the_selection_the_page_names_it(two_more_states):
    at = actors_at(actors=["CN"])

    assert labels(at) == ["China: 1 incident", "No state named: 0 incidents"]
    assert "Only one state is named in the selection: China." in [
        c.value for c in at.caption
    ]


def test_the_table_of_the_states_follows_the_captions_and_lists_every_state_and_no_state_named(
    two_more_states,
):
    at = actors_at()

    assert [h.value for h in at.main.header] == [
        "States named by the sources",
        "Groups named by the sources",
    ]
    assert states_rows(at) == [
        ["Russian Federation", 9, 1, 8, 0, 0],
        ["No state named", 7, None, None, None, None],
        ["China", 1, 0, 0, 1, 0],
        ["Ukraine", 1, 0, 1, 0, 0],
    ]
    leaves = page_leaves(at)
    kinds = [leaf.type for leaf in leaves]
    each_count = next(
        i
        for i, leaf in enumerate(leaves)
        if leaf.type == "caption" and leaf.value.startswith("Each count is")
    )
    assert kinds[each_count + 1 : each_count + 4] == ["header", "space", "dataframe"]


def test_the_origin_column_counts_the_origin_only_incidents_and_the_sentence_links_the_data_page(
    origin_only_ukraine,
):
    at = actors_at()

    assert states_rows(at) == [
        ["Russian Federation", 9, 1, 8, 0, 0],
        ["No state named", 7, None, None, None, None],
        ["China", 1, 0, 0, 1, 0],
        ["Ukraine", 1, 0, 1, 0, 1],
    ]
    (table,) = [t for t in at.dataframe if "official" in t.value.columns]
    column = json.loads(table.proto.columns)["origin_only"]
    assert column["label"] == "Origin of the group only"
    assert column["help"]
    sentence = next(c.value for c in at.caption if c.value.startswith("The column"))
    assert sentence == (
        "The column Origin of the group only counts the incidents in which every "
        "row that names the state names it only as the country of origin of the "
        "group. The rule is in the section What the data includes of the page "
        "Data and method."
    )
    leaves = page_leaves(at)
    after = next(
        i
        for i, leaf in enumerate(leaves)
        if leaf.type == "caption" and leaf.value == sentence
    )
    link = leaves[after + 1]
    assert link.proto.label == "Data and method"
    follow_page_link(at, link)
    assert [t.value for t in at.title] == ["Data and method"]


def test_the_french_actors_page_translates_the_origin_column_and_its_sentence(
    origin_only_ukraine, real_french_catalogue, language
):
    at = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    open_page(at, "actors")
    i18n.set_language_provider(lambda: "en")

    (table,) = [t for t in at.dataframe if "official" in t.value.columns]
    column = json.loads(table.proto.columns)["origin_only"]
    assert column["label"] not in ("", "Origin of the group only")
    assert column["help"] != ""
    leaves = page_leaves(at)
    link = next(
        i
        for i, leaf in enumerate(leaves)
        if getattr(leaf.proto, "label", "") == "Données et méthode"
    )
    assert leaves[link - 1].type == "caption"
    assert leaves[link - 1].value
    assert "Origin of the group only" not in leaves[link - 1].value
    assert "The rule is in the section" not in leaves[link - 1].value


def test_with_no_state_in_the_selection_the_page_draws_only_the_no_state_expander(
    sample_data_dir,
):
    at = actors_at(attributions=["none"])

    assert labels(at) == ["No state named: 9 incidents"]
    assert states_rows(at) == [["No state named", 9, None, None, None, None]]
    assert not [c for c in at.caption if c.value.startswith("Only one state")]


def test_the_no_state_link_opens_the_incidents_page_on_the_incidents_with_no_attribution(
    two_more_states,
):
    at = actors_at()
    i18n.set_language_provider(lambda: "fr")
    toggle(at, "actor_none", True)
    assert not at.main.button

    follow_link(at, "List the incidents with no attribution")

    assert [t.value for t in at.title] == ["Incidents"]
    assert at.multiselect(key="attributions").value == ["none"]
    assert at.query_params["attributions"] == "none"
    assert at.query_params["where"] == "all"


def test_the_link_of_an_open_state_lists_the_incidents_that_its_expander_counts(
    two_more_states,
):
    at = actors_at()
    toggle(at, "actor_CN", True)
    assert [
        l.proto.label
        for l in page_links(at)
        if l.proto.label.startswith("List the incidents of")
    ] == [
        "List the incidents of Russian Federation",
        "List the incidents of China",
    ]
    assert {
        l.proto.icon
        for l in page_links(at)
        if l.proto.label.startswith("List the incidents of")
    } == {":material/list:"}

    follow_link(at, "List the incidents of China")

    assert [t.value for t in at.title] == ["Incidents"]
    assert at.multiselect(key="actors").value == ["CN"]
    assert at.query_params["where"] == "all"
    assert len(incidents_table(at).value) == 1


def test_every_text_of_the_page_is_french_with_the_french_catalogue(
    two_more_states, named_groups, marked_french_catalogue, language
):
    at = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    open_page(at, "actors")
    i18n.set_language_provider(lambda: "fr")
    toggle(at, "actor_none", True)

    assert [text for text in page_texts(at) if "[fr]" not in text] == []
    assert charts_in(box_of(at, "actor_RU")) > 0
    assert charts_in(box_of(at, "actor_none")) > 0
    assert groups_table(at).value["group"].tolist() == ["APT28", "Killnet", "Sandworm"]
    assert [t.label for t in at.text_input] == ["[fr] Name or alias"]


def test_the_timelines_of_the_actors_page_fade_the_bin_of_the_data_date(
    sample_data_dir, monkeypatch
):
    fetch_dated(monkeypatch, "2025-09-30")
    at = actors_at()

    timeline = pio.from_json(at.get("plotly_chart")[0].proto.spec)
    assert any(
        opacity == 0.5 for trace in timeline.data for opacity in trace.marker.opacity
    )


@pytest.mark.parametrize(
    ("sentence", "one", "many"),
    [
        (
            texts.selection_size,
            "1 incident in the selection.",
            "1,009 incidents in the selection.",
        ),
        (
            lambda count: texts.state_incidents_label("China", count),
            "China: 1 incident",
            "China: 1,009 incidents",
        ),
        (
            texts.no_state_named_label,
            "No state named: 1 incident",
            "No state named: 1,009 incidents",
        ),
        (texts.level_incidents, "1 incident", "1,009 incidents"),
    ],
    ids=["selection", "state-expander", "no-state-expander", "level-caption"],
)
def test_a_count_sentence_has_a_thousands_separator_and_the_form_follows_the_count(
    sentence, one, many
):
    assert sentence(1) == one
    assert sentence(1009) == many


def test_every_timeline_of_the_actors_page_shares_one_range_that_holds_the_first_and_last_bins(
    two_more_states,
):
    at = actors_at()
    toggle(at, "actor_none", True)
    toggle(at, "actor_CN", True)

    figures = [pio.from_json(c.proto.spec) for c in at.get("plotly_chart")]
    ranged = [f.layout.xaxis.range for f in figures if f.layout.xaxis.range]
    timelines = [
        c
        for c in at.caption
        if c.value in {"Incidents per week", "Incidents per month"}
    ]

    assert len(ranged) == len(timelines) > 3
    assert len({tuple(r) for r in ranged}) == 1
    bars = [
        pd.Timestamp(x)
        for f in figures
        if f.layout.xaxis.range
        for t in f.data
        for x in t.x
    ]
    low, high = (pd.Timestamp(x) for x in ranged[0])
    assert low < min(bars)
    assert max(bars) < high


def test_an_expander_runs_the_counts_of_its_state_only_on_its_first_opening_and_a_filter_change_runs_them_again(
    two_more_states, derived_runs
):
    at = actors_at()
    assert derived_runs["state_level"] == [
        ("RU", "official"),
        ("RU", "assessed"),
        ("RU", "claimed"),
    ]
    assert len(derived_runs["state_panels"]) == 1
    assert len(derived_runs["no_state_named"]) == 1
    assert len(derived_runs["top_states"]) == 1

    toggle(at, "actor_CN", True)
    assert derived_runs["state_level"][3:] == [
        ("CN", "official"),
        ("CN", "assessed"),
        ("CN", "claimed"),
    ]
    toggle(at, "actor_CN", False)
    toggle(at, "actor_CN", True)
    assert len(derived_runs["state_level"]) == 6
    assert len(derived_runs["state_panels"]) == 1
    assert len(derived_runs["no_state_named"]) == 1
    assert len(derived_runs["top_states"]) == 1

    at.multiselect(key="domains").set_value(["espionage", "air"]).run()
    assert not at.exception, [error.value for error in at.exception]
    assert len(derived_runs["state_panels"]) == 2
    assert len(derived_runs["no_state_named"]) == 2
    assert len(derived_runs["top_states"]) == 2
    assert derived_runs["state_level"][6:] == [
        ("CN", "official"),
        ("CN", "assessed"),
        ("CN", "claimed"),
    ]


def test_two_sessions_in_two_languages_each_read_the_actors_counts_in_their_own(
    two_more_states, marked_french_catalogue, language
):
    french = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    open_page(french, "actors")
    english = run_app("en")
    i18n.set_language_provider(lambda: "en")
    open_page(english, "actors")

    i18n.set_language_provider(lambda: "fr")
    toggle(french, "actor_none", True)
    i18n.set_language_provider(lambda: "en")
    toggle(english, "actor_none", True)

    assert all(label.startswith("[fr] ") for label in labels(french))
    assert not any("[fr]" in label for label in labels(english))
    assert any("[fr] Air" in c.proto.spec for c in french.get("plotly_chart"))
    assert not any("[fr]" in c.proto.spec for c in english.get("plotly_chart"))


def test_a_second_session_draws_the_same_actors_charts_as_the_first(
    two_more_states,
):
    first = actors_at()
    toggle(first, "actor_none", True)
    toggle(first, "actor_CN", True)
    first_specs = [c.proto.spec for c in first.get("plotly_chart")]

    second = actors_at()
    toggle(second, "actor_none", True)
    toggle(second, "actor_CN", True)

    assert [c.proto.spec for c in second.get("plotly_chart")] == first_specs
    assert labels(second) == labels(first)


def test_with_no_match_the_title_comes_before_the_message_and_nothing_follows(
    sample_data_dir,
):
    at = open_page(run_app(), "actors")
    at.multiselect(key="sources").set_value([]).run()

    assert not at.exception
    kinds = [leaf.type for leaf in main_leaves(at)]
    assert kinds.index("title") < kinds.index("info")
    assert drawn_after_the_message(at) == []
    assert [title.value for title in at.title] == ["Actors"]
    assert at.info[0].value == "No incident matches these filters."
    assert not at.expander
    assert not at.get("plotly_chart")
    assert not page_links(at)


@pytest.fixture
def named_groups(sample_data_dir, monkeypatch):
    """Name groups in four EODI rows and serve a small `threat_actors` table.

    The rows name APT28 and Sandworm, APT28, Killnet, and no group. Sandworm has
    no row in the table, and Killnet has no alias and a curated country.
    """
    eodi = read_events("eodi")
    ids = eodi["event_id"].tolist()[:4]
    names = dict(zip(ids, ["APT28; Sandworm", "APT28", "Killnet", None], strict=True))
    eodi["actor_name"] = eodi["event_id"].map(names)
    eodi.to_csv(events_path("eodi"), index=False)
    table = pd.DataFrame(
        {
            "actor": ["APT28", "Killnet"],
            "aliases": [["FANCY BEAR", "Sofacy"], []],
            "country": ["RU", "RU"],
            "country_source": ["misp-galaxy", "curation"],
            "country_publisher": [None, "Flashpoint"],
            "country_quote": [None, "likely based in Russia"],
        }
    )
    monkeypatch.setattr(hub, "fetch_actors", lambda commit: table)


def groups_table(at: AppTest):
    (table,) = [t for t in at.dataframe if "group" in t.value.columns]
    return table


def type_in_search(at: AppTest, text: str) -> AppTest:
    at.text_input(key="actor_group_search").set_value(text).run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def test_the_groups_block_ends_the_page_after_the_last_expander(
    two_more_states, named_groups
):
    at = actors_at()

    assert labels(at) == [
        "Russian Federation: 9 incidents",
        "No state named: 7 incidents",
        "China: 1 incident",
        "Ukraine: 1 incident",
    ]

    kinds = [child.type for child in page_column(at).children.values()]
    last_expander = max(i for i, kind in enumerate(kinds) if kind == "expander")
    assert kinds[last_expander + 1] == "header"
    assert [h.value for h in at.main.header][-1] == "Groups named by the sources"
    assert [h.proto.tag for h in at.main.header][-1] == "h2"
    assert (
        "The country of a group is its country of origin, not proof that a state "
        "directs it. Sources that name groups: EODI."
    ) in [c.value for c in at.caption]
    assert [t.label for t in at.text_input] == ["Name or alias"]


def test_the_groups_table_has_the_columns_in_order_and_the_values_of_the_rows(
    named_groups,
):
    table = groups_table(actors_at())

    columns = json.loads(table.proto.columns)
    assert list(table.proto.column_order) == [
        "group",
        "aliases",
        "incidents",
        "sources",
        "country",
        "country_by",
        "words",
    ]
    assert columns["group"]["pinned"] is True
    assert "width" not in columns["group"]
    assert columns["incidents"]["type_config"]["format"] == "%,d"
    rows = table.value.set_index("group")
    assert list(rows.loc["APT28", "aliases"]) == ["FANCY BEAR", "Sofacy"]
    assert rows.loc["APT28", "country_by"] == "MISP galaxy"
    assert rows.loc["Killnet", "country_by"] == "Flashpoint"
    assert rows.loc["Killnet", "words"] == "likely based in Russia"


def test_a_text_narrows_the_groups_and_clearing_it_restores_the_table(named_groups):
    at = actors_at()
    before = groups_table(at).value.copy()

    type_in_search(at, "fancy bear")
    assert groups_table(at).value["group"].tolist() == ["APT28"]
    assert not at.info

    type_in_search(at, "")
    pd.testing.assert_frame_equal(groups_table(at).value, before)


def test_a_text_that_matches_no_group_shows_the_line_and_keeps_the_field(named_groups):
    at = type_in_search(actors_at(), "zzzz")

    assert [i.value for i in at.info] == ["No group matches this name or alias."]
    assert not [t for t in at.dataframe if "group" in t.value.columns]
    assert at.text_input(key="actor_group_search").value == "zzzz"


def test_with_no_group_in_the_selection_the_block_gives_the_line_and_no_field(
    named_groups,
):
    at = actors_at(sources=["leiden"])

    captions = [c.value for c in at.caption]
    assert "No source names a group in the selection." in captions
    assert any(c.endswith("Sources that name groups: EODI.") for c in captions)
    assert not at.text_input
    assert not [t for t in at.dataframe if "group" in t.value.columns]


def test_with_no_group_in_the_published_data_the_caption_has_no_sources_sentence(
    sample_data_dir,
):
    captions = [c.value for c in actors_at().caption]

    assert not [c for c in captions if "Sources that name groups" in c]
    assert "No source names a group in the selection." in captions


def test_when_the_table_cannot_be_read_the_block_has_three_columns_and_the_note(
    named_groups, monkeypatch
):
    monkeypatch.setattr(hub, "fetch_actors", missing_actors_table)
    at = actors_at()

    assert list(groups_table(at).proto.column_order) == [
        "group",
        "incidents",
        "sources",
    ]
    assert (
        "The aliases and the countries of the groups could not be read, so the "
        "search covers the group names only."
    ) in [c.value for c in at.caption]


def date_the_china_incident_before_the_scope():
    """Start the only incident of China before 2022, so no bar draws it."""
    eodi = read_events("eodi")
    row = eodi["event_id"] == "eodi:EODI-2025-00001"
    eodi.loc[row, ["date", "date_precision"]] = ["2021-06-01", "day"]
    eodi.to_csv(events_path("eodi"), index=False)


def test_a_group_with_no_bar_shows_the_note_in_place_of_its_timeline_and_the_other_groups_start_at_their_first_bar(
    two_more_states,
):
    date_the_china_incident_before_the_scope()

    at = actors_at()
    toggle(at, "actor_CN", True)
    box = box_of(at, "actor_CN")
    box.toggle[0].set_value(True).run()

    box = box_of(at, "actor_CN")
    assert "China: 1 incident" in labels(at)
    assert charts_in(box) == CHART_COUNT_OF_A_LEVEL - 1
    (note,) = [c.value for c in box.caption if "left out of the bars" in c.value]
    assert note == (
        "1 incident is left out of the bars, because it starts before 1 January "
        "2022, the first day that the tracker covers (2021: 1). It still counts in "
        "the totals."
    )
    tables = [t.proto.alt for t in box.dataframe]
    assert any(name.startswith("Incidents per domain") for name in tables)
    assert not any(name.startswith("Incidents per month") for name in tables)
    russia = pio.from_json(at.get("plotly_chart")[0].proto.spec)
    assert pd.Timestamp(russia.layout.xaxis.range[0]) > pd.Timestamp("2021-12-01")
