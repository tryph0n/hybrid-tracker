"""The dashboard run headless with AppTest, on samples."""

import collections
import copy
import dataclasses
import importlib
import io
import json
import logging
import re
import threading
import zipfile
from collections.abc import Callable
from datetime import date
from itertools import pairwise
from unittest.mock import create_autospec
from urllib.parse import parse_qs

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import pyarrow as pa
import pytest
import streamlit as st
from babel.messages.pofile import read_po
from colour_helpers import config_theme
from conftest import (
    APP,
    EVENT_SOURCES,
    FIXTURES,
    OPEN_SOURCES,
    REAL_LOCALES,
    REVISION,
    REVISION_DATE,
    ROOT,
    docs_anchors,
    events_path,
    geonames_archive,
    read_all_events,
    read_events,
    recorded_payloads,
    set_hub_fakes,
)
from figure_helpers import decoded
from streamlit.dataframe_util import convert_arrow_bytes_to_pandas_df
from streamlit.elements.lib import policies
from streamlit.proto.Block_pb2 import Block
from streamlit.proto.Metric_pb2 import Metric as MetricProto
from streamlit.testing.v1 import AppTest
from streamlit.testing.v1.element_tree import Block as TreeBlock
from streamlit.util import calc_hash
from test_check_translations import check
from test_data_page_sources import texts_not_read
from test_data_sources import source_text

import tracker
from app import (
    cache,
    data_limits,
    data_method_limits,
    data_places,
    data_sources,
    filter_query,
    language,
    page_incidents,
    sidebar,
    where,
)
from app.data_sections import Item
from tracker import clock, gnss_cells
from tracker.addresses import PRIVACY_CONTACT
from tracker.clock import utc_today
from tracker.display import (
    charts,
    formats,
    gnss_look,
    gnss_view,
    hub,
    i18n,
    layers,
    privacy,
    site,
)
from tracker.display.basemap import basemap, read_style
from tracker.display.basemap_files import read_files
from tracker.display.hub import Published
from tracker.display.i18n import lazy_gettext
from tracker.display.labels import ATTRIBUTION_LABELS, SHOWN_NAMES
from tracker.display.pages import PROJECT_SENTENCE, WARNING
from tracker.display.texts import SITE_NAME
from tracker.display.unused_sources import SOURCE_GROUPS, docs_links, group_table
from tracker.display.views import DEFAULT_STATUSES, default_filters
from tracker.pipeline import build, ingest, quality
from tracker.reference import actors, geonames
from tracker.schema import (
    ATTRIBUTIONS,
    CATEGORY_DOMAINS,
    DOMAINS,
    EUROPEAN_STATES,
    PUBLISHED_COLUMNS,
    read_csv,
)
from tracker.sources import (
    CONTEXT_TABLES,
    DATASETS,
    DOCS_URL,
    REFERENCES,
    SOURCES,
    stanford,
)
from tracker.store import LocalBackend, Payload, Store

PAGE_PATHS = [
    "overview",
    "map",
    "countries",
    "actors",
    "events",
    "data",
    "credits",
    "about",
    "privacy",
]
"""The address path of each page of the app: a test of the menu keeps it equal to the pages."""


@pytest.fixture(autouse=True)
def clear_streamlit_cache():
    """The app caches the events and the figures: every test starts with none."""
    st.cache_resource.clear()


@pytest.fixture(autouse=True)
def fake_hub(hub_fetches):
    """The app reads the Hub through `hub_fetches`, never the network."""


def run_app(lang: str | None = None) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=30)
    if lang:
        at.query_params["lang"] = lang
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def run_map(lang: str | None = None) -> AppTest:
    """The Geography page of a new session, opened from the Overview page as a browser does."""
    at = run_app(lang)
    if lang:
        i18n.set_language_provider(lambda: lang)
    return open_page(at, "map")


def page_column(at: AppTest) -> TreeBlock:
    """The block of the centred column that holds the language switch, the page and the footer."""
    (outer,) = at.main.children.values()
    (column,) = outer.children.values()
    return column


def open_page(at: AppTest, url_path: str) -> AppTest:
    """Open the page with this address path in a session that has run, as a browser.

    `AppTest.switch_page` takes only a page file and raises `ValueError` for a
    page built from a function, and every page of the app is one. Streamlit gives
    a page the id `calc_hash(url_path)`, and a run asks for the page in the private
    `_page_hash`: change this helper when AppTest can switch to such a page. The
    query parameters are cleared first, as a browser clears the parameters that no
    widget is bound to; AppTest sends them again on each run.
    """
    at.query_params.clear()
    at._page_hash = calc_hash(url_path)
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def open_address(at: AppTest, page_hash: str, query: str) -> AppTest:
    """Open the page with this hash with this query string in a session that has run.

    The browser sends the query string of a link with the click on it: the
    session keeps its state and the address is the one of the link.
    """
    at.query_params.clear()
    for key, values in parse_qs(query, keep_blank_values=True).items():
        at.query_params[key] = values
    at._page_hash = page_hash
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def link_with_label(at: AppTest, label: str):
    """The one page link of the page with this label."""
    (link,) = [i for i in page_links(at) if i.proto.label == label]
    return link


def follow_link(at: AppTest, label: str) -> AppTest:
    """Follow the page link with this label with a plain click, in the same session.

    `PageLink` is read-only in AppTest, so the test reads the page and the query
    string of the link and opens that address, as the browser does on a click.
    """
    return follow_page_link(at, link_with_label(at, label))


def follow_page_link(at: AppTest, link) -> AppTest:
    """Follow this page link with a plain click, as `follow_link` does."""
    return open_address(at, link.proto.page_script_hash, link.proto.query_string)


@pytest.fixture(scope="module")
def default_page(tmp_path_factory):
    """The page with the default filters and the fixture data, run once.

    The tests that use it only read it: none runs it again, sets a value or
    changes the data. It sets the Hub fakes of `hub_fetches`, which a module
    fixture cannot use.
    """
    published = tmp_path_factory.mktemp("default-page") / "published.parquet"
    read_all_events().to_parquet(published)
    with pytest.MonkeyPatch.context() as patch:
        set_hub_fakes(patch, lambda revision: (published, REVISION, REVISION_DATE))
        st.cache_resource.clear()
        return run_app()


@pytest.fixture(scope="module")
def map_page(tmp_path_factory):
    """The Geography page with the default filters and the fixture data, run once.

    It is read only, as `default_page` is. It writes its own published file from
    the same fixture data, and sets the Hub fakes of `hub_fetches`, which a module
    fixture cannot use.
    """
    published = tmp_path_factory.mktemp("map-page") / "published.parquet"
    read_all_events().to_parquet(published)
    with pytest.MonkeyPatch.context() as patch:
        set_hub_fakes(patch, lambda revision: (published, REVISION, REVISION_DATE))
        st.cache_resource.clear()
        return run_map()


def metrics(at: AppTest) -> dict[str, str]:
    return {metric.label: metric.value for metric in at.metric}


def official_count(at: AppTest) -> int:
    """The incidents with an official attribution, from the help of the figure."""
    figure = next(m for m in at.metric if m.label == "Officially attributed")
    return int(re.match(r"([\d,]+) of ", figure.help).group(1).replace(",", ""))


def incident_count(at: AppTest) -> int:
    """The incidents of the selection, from the figure "Incidents"."""
    (total,) = [metric.value for metric in at.metric if metric.label == "Incidents"]
    return int(total.replace(",", ""))


def expected_events(events):
    """Rows shown with the default filters: every status except dismissed."""
    return events[events["event_status"] != "dismissed"]


def chart(at: AppTest, index: int):
    return pio.from_json(at.get("plotly_chart")[index].proto.spec)


def body_notes(at: AppTest) -> list[str]:
    """The chart notes and count lines, as markdown."""
    return [md.value for md in at.markdown]


def captions(at: AppTest) -> str:
    """Every caption and every note of a chart, whatever its element."""
    return " ".join([caption.value for caption in at.caption] + body_notes(at))


def info_texts(at: AppTest) -> list[str]:
    return [info.value for info in at.info]


def dismiss_vilnius():
    """Set the sample row `EODI-2025-00112` to dismissed: no sample row is."""
    eodi = read_events("eodi")
    eodi.loc[eodi["event_id"] == "eodi:EODI-2025-00112", "event_status"] = "dismissed"
    eodi.to_csv(events_path("eodi"), index=False)


def share_places(count: int):
    """Move `count` shown, located EODI events and the dismissed ones to one place."""
    dismiss_vilnius()
    eodi = read_events("eodi")
    located = eodi[eodi["lat"].notna()]
    shown = expected_events(located)
    dismissed = located[located["event_status"] == "dismissed"]
    place = shown.iloc[0][["lat", "lon"]].tolist()
    eodi.loc[shown.index[:count].append(dismissed.index), ["lat", "lon"]] = place
    eodi.to_csv(events_path("eodi"), index=False)


def official_help(at: AppTest) -> str:
    return next(m.help for m in at.metric if m.label == "Officially attributed")


def test_counts_on_the_samples(sample_data_dir):
    at = run_app()
    shown = expected_events(read_all_events())
    codes = {code for cell in shown["countries"].dropna() for code in cell.split(";")}
    kpis = metrics(at)
    assert incident_count(at) == 18
    assert len(codes) == 22
    assert kpis["Countries affected"] == str(len(codes & EUROPEAN_STATES)) == "20"
    assert kpis["Officially attributed"] == "5.6%"
    assert "1 of 18 incidents have an official attribution" in official_help(at)
    assert "Russian Federation 1" in official_help(at)
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert not at.exception
    assert metrics(at)["Officially attributed"] == "0.0%"
    assert incident_count(at) == 8


EODI_SHOWN = "EODI — European Observatory of Drone Incidents"
LEIDEN_SHOWN = "Leiden — Russian Operations Against Europe Dataset, 2022-2025"


def test_each_filter_starts_with_its_default_selection(sample_data_dir):
    at = run_app()
    sources = at.multiselect(key="sources")
    assert sources.options == ["EODI", "Leiden"]
    assert sources.value == list(OPEN_SOURCES)
    domains = at.multiselect(key="domains")
    assert len(domains.options) == len(DOMAINS)
    assert domains.value == DOMAINS
    attributions = at.multiselect(key="attributions")
    assert len(attributions.options) == len(ATTRIBUTIONS)
    assert attributions.value == ATTRIBUTIONS
    assert "dismissed" not in at.multiselect(key="statuses").value


def test_every_chart_is_coloured_by_domain(sample_data_dir):
    at = run_app()
    names = {trace.name for trace in chart(at, 0).data}
    assert names == {"Air", "Espionage", "Information", "Sabotage", "Violence"}
    open_page(at, "map")
    assert {trace.name for trace in chart(at, 0).data} == {"Air"}


NONE_LABEL = "No attribution in the source"
HOVER_LABELS = ("Date", "Place", "Category", "Attribution", "Attributed by", "Actors")


def hovers(at: AppTest) -> list[str]:
    """The hover text of every marker of the points map."""
    return [text for trace in chart(at, 0).data for text in trace.hovertext]


def single_hovers(at: AppTest) -> list[dict[str, str]]:
    """The fields of the hover of each place with one incident, by label.

    A line with no colon goes on the value above it: the hover wraps long lines.
    The title, which also wraps, comes before the line "Date".
    """
    found = []
    for hover in hovers(at):
        lines = hover.split("<br>")
        if "incidents here" in lines[0]:
            continue
        fields: dict[str, str] = {}
        key = None
        for line in lines[
            lines.index(next(x for x in lines if x.startswith("Date:"))) :
        ]:
            label, colon, value = line.partition(":")
            if colon:
                key, fields[label] = label, value.strip()
            else:
                fields[key] = f"{fields[key]} {line}"
        found.append(fields)
    return found


def marker_counts(fig) -> list[int]:
    """The points of the points map, one for each incident."""
    return [1 for trace in fig.data for _ in decoded(trace.lat)]


def hover_rows(at: AppTest) -> list[tuple]:
    return [
        tuple(fields[label] for label in HOVER_LABELS) for fields in single_hovers(at)
    ]


def hover_words(at: AppTest) -> set[str]:
    return {str(value).lower() for row in hover_rows(at) for value in row}


def test_map_hover_of_an_unattributed_event_shows_the_data(sample_data_dir):
    at = run_app()
    table = incidents_table(at).value
    assert {"attribution_label", "attributed_by_label", "end_date"} <= set(
        table.columns
    )
    assert "Polish government" in set(table["attributed_by_label"])
    open_page(at, "map")
    hanover = (
        "2025-12-26",
        "Hanover, Germany",
        "Airport disruption",
        NONE_LABEL,
        "",
        "",
    )
    assert hanover in hover_rows(at)
    assert not {"nan", "none"} & hover_words(at)


def test_credits_every_source(sample_data_dir):
    at = run_app()
    table = sources_table(at).value
    assert list(table["Short name"]) == ["EODI", "Leiden"]
    assert list(table["Source"]) == [
        "European Observatory of Drone Incidents",
        "Russian Operations Against Europe Dataset, 2022-2025",
    ]
    assert list(table["Licence"]) == [
        source.licence for source in OPEN_SOURCES.values()
    ]
    credits_text = credits_page_text(at)
    for source in OPEN_SOURCES.values():
        assert source.citation in credits_text


def test_the_data_page_says_it_ignores_the_filters_and_explains_the_rows_count(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    assert [title.value for title in at.title] == ["Data and method"]
    assert at.caption[0].value == (
        "Every figure on this page is about the whole published data and "
        "ignores the filters."
    )
    help_text = json.loads(sources_table(at).proto.columns)["Rows"]["help"]
    assert "whatever the filters" in help_text
    assert "One incident can have rows from several sources" in help_text
    assert "Blank: the source holds no incidents" in help_text


def test_the_published_datasets_section_links_each_dataset_with_its_licence(
    sample_data_dir, monkeypatch
):
    monkeypatch.setitem(DATASETS, "open", "someone/renamed-open")
    monkeypatch.setitem(DATASETS, "nc", "someone/renamed-nc")

    at = open_page(run_app(), "data")

    texts = [md.value for md in at.markdown]
    assert (
        "Open dataset: CC BY 4.0, on the Hub as [someone/renamed-open]"
        "(https://huggingface.co/datasets/someone/renamed-open)"
    ) in texts
    assert (
        "NonCommercial dataset: CC BY-NC 4.0, on the Hub as [someone/renamed-nc]"
        "(https://huggingface.co/datasets/someone/renamed-nc)"
    ) in texts
    assert not [i for i in page_links(at) if i.proto.label == "About"]


def test_the_data_page_shows_the_definitions_the_inclusion_rule_the_limits_and_the_links(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")

    at = open_page(run_app(), "data")

    assert [t.proto.alt for t in at.table if "Meaning" in t.value.columns] == [
        'Definitions of the values of "Domain"',
        'Definitions of the values of "Attribution"',
        'Definitions of the values of "Event status"',
    ]
    text = " ".join(md.value for md in at.markdown)
    assert "Terrorism and common crime with no state link stay out." in text
    assert "not an inference of the project" in text
    assert "the state being the country of origin of the group" in text
    assert "No rule joins two rows of one source" in text
    assert "Counts over time follow the coverage of each source" in text
    assert "Some dates are to the month or the year only" in text
    assert (
        "(https://github.com/tryph0n/hybrid-tracker/issues/new?template=data-error.yml)"
    ) in text
    assert "Report an error in the source data to that source." in text
    assert not at.exception


def test_the_data_page_shows_the_limits_of_the_method_above_the_measured_counts(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    texts = [md.value for md in at.markdown]
    (dates,) = [n for n, text in enumerate(texts) if text.startswith("Some dates are")]
    (counts,) = [n for n, text in enumerate(texts) if text.startswith("The counts of")]
    assert texts[dates + 1 : counts] == data_method_limits.limits(list(OPEN_SOURCES))


def test_the_data_page_shows_the_measured_counts_of_the_open_sources_only(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    steps = table_with(at, "Filters", {"Step", "Rows left"}).value
    assert sorted(steps["Short name"].unique()) == ["EODI", "Leiden"]
    text = " ".join(md.value for md in at.markdown)
    assert f"measured on {data_limits.MEASURE_DATE}" in text
    assert "CEDB" not in text
    assert "One cyber incident is" not in text
    assert "add up to the" not in text
    assert "Some sources record as the state" not in text


def test_the_data_page_shows_the_steps_of_the_run_for_its_published_sources(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    (steps,) = [md.value for md in at.markdown if "**Choice of sources.**" in md.value]
    assert steps.startswith("1. ")
    assert "of EODI and Leiden rows" in steps
    assert "CEDB" not in steps


def test_the_data_page_says_what_one_cyber_incident_is_and_what_still_counts_twice(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")

    at = open_page(run_app(), "data")

    steps = table_with(at, "Filters", {"Step", "Rows left"}).value
    assert "CEDB" in set(steps["Short name"])
    text = " ".join(md.value for md in at.markdown)
    assert "One cyber incident is the attacks of one actor on one target" in text
    assert "when more than 7 days pass between two recorded attacks" in text
    assert "A new CEDB row that repeats a recorded incident counts twice until" in text
    assert "on a whole wave of attacks counts beside the rows of its targets" in text
    assert f"the cyber rows of the data of {data_limits.MEASURE_DATE}" in text
    for item in data_limits.TWICE_ITEMS:
        assert str(item.text) in text


def test_the_counts_of_the_filters_table_agree_with_the_totals_below_it():
    published = {step.source: step.rows_left for step in data_limits.STEPS}
    for source in published:
        left = [s.rows_left for s in data_limits.STEPS if s.source == source]
        assert left == sorted(left, reverse=True)

    cyber = published["cedb"] + published["eurepoc"]
    assert f"the {sum(published.values()):,} rows of" in str(
        data_limits.FILTERS_TOTAL.text
    )
    assert f"against {cyber:,} published rows" in str(data_limits.LEFT_OUT_TOTAL.text)


def test_the_data_page_draws_the_coverage_chart_and_says_the_freshness_figures_are_missing(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    (chart,) = at.get("plotly_chart")
    drawn = pio.from_json(chart.proto.spec).data[0]
    assert list(drawn.y) == [SOURCES[name].short_name for name in OPEN_SOURCES]
    assert "A rise in counts can follow a new source" in captions(at)
    assert info_texts(at) == ["The freshness figures are missing: no quality table."]
    assert_alerts_link(at)
    assert not at.exception


def quality_table(runs: list[tuple]) -> pd.DataFrame:
    """A quality table of the given runs: run time, source, rows, added, removed, newest event."""
    return pd.DataFrame(
        runs,
        columns=[
            "run_at",
            "source",
            "rows",
            "rows_added",
            "rows_removed",
            "latest_event_date",
        ],
    ).assign(last_fetch_at="2026-11-26T02:00:00+00:00")


def test_the_data_page_shows_the_newest_quality_row_of_each_published_source(
    sample_data_dir, monkeypatch
):
    drop_source("leiden")
    runs = [
        ("2026-11-25T03:00:00+00:00", "eodi", 10, 1, 0, "2026-11-20"),
        ("2026-11-26T03:00:00+00:00", "eodi", 12, 3, 1, "2026-11-24"),
        ("2026-11-26T03:00:00+00:00", "leiden", 5, 0, 0, "2023-08-31"),
    ]
    quality = quality_table(runs)
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)

    at = open_page(run_app(), "data")

    table = table_with(at, "Freshness", {"Newest event"}).value
    assert table.to_dict("records") == [
        {
            "Short name": SOURCES["eodi"].short_name,
            "Rows": 12,
            "Added": 3,
            "Removed": 1,
            "Newest event": "2026-11-24",
            "Last fetch": "2026-11-26 02:00 UTC",
        }
    ]
    assert info_texts(at) == []
    assert_alerts_link(at)


def test_the_short_name_is_pinned_with_no_width_in_the_sources_and_freshness_tables(
    sample_data_dir, monkeypatch
):
    quality = quality_table(
        [("2026-11-26T03:00:00+00:00", "eodi", 12, 3, 1, "2026-11-24")]
    )
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)

    at = open_page(run_app(), "data")

    for table in (
        sources_table(at),
        table_with(at, "Freshness", {"Newest event"}),
    ):
        column = json.loads(table.proto.columns)["Short name"]
        assert column["pinned"] is True
        assert "width" not in column


def assert_alerts_link(at: AppTest) -> None:
    """The page has one link_button: the link to the open source alerts."""
    (link,) = at.get("link_button")
    assert link.proto.label == "Open source alerts"
    assert link.proto.url == (
        "https://github.com/tryph0n/hybrid-tracker/issues"
        "?q=is%3Aissue+is%3Aopen+label%3Asource-alert"
    )
    assert link.proto.icon == ":material/open_in_new:"


def section_anchors(at: AppTest) -> list[tuple[str, str]]:
    """The heading text and the anchor of each level 2 heading of the page, in order."""
    return [(h.proto.body, h.proto.anchor) for h in at.main.get("header")]


SECTION_ANCHORS = [
    "sources",
    "period-covered-by-each-source",
    "what-each-source-records",
    "freshness-of-each-source",
    "definitions",
    "what-the-data-includes",
    "how-the-data-is-made",
    "known-limits",
    "each-source",
    "places",
    "sources-that-are-not-used",
    "report-an-error",
    "published-datasets",
]


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_data_page_lists_a_link_to_each_section_with_its_fixed_anchor(
    sample_data_dir, marked_french_catalogue, language, lang
):
    at = run_app(lang)
    i18n.set_language_provider(lambda: lang)
    at = open_page(at, "data")
    i18n.set_language_provider(lambda: "en")

    sections = section_anchors(at)
    assert [anchor for _, anchor in sections] == SECTION_ANCHORS
    assert ("[fr] " in sections[0][0]) == (lang == "fr")
    lists = [m.value for m in at.markdown if m.value.startswith("- ")]
    (listing,) = [text for text in lists if "(#sources)" in text]
    assert listing.splitlines() == [
        f"- [{text}](#{anchor})" for text, anchor in sections
    ]


def drawn_between(at: AppTest, start: str, end: str) -> list:
    """The elements of the page from the heading with the anchor `start` to that of `end`."""
    drawn = list(page_column(at).children.values())
    anchors = [getattr(element.proto, "anchor", "") for element in drawn]
    return drawn[anchors.index(start) : anchors.index(end)]


def test_each_source_shows_the_sections_and_the_sentences_of_the_listed_sources_only(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_cedb(monkeypatch, tmp_path)
    text = source_text(
        Item((), lazy_gettext("Cyber events.")),
        Item(("leiden",), lazy_gettext("Leiden is listed.")),
        Item(("eurepoc",), lazy_gettext("EuRepoC is not listed.")),
    )
    home = {"eurepoc": lambda: text, "cedb": lambda: text}
    monkeypatch.setattr(data_sources, "SOURCE_TEXTS", home)
    monkeypatch.setattr(data_sources, "REFERENCE_TEXTS", {})

    at = open_page(run_app(), "data")

    part = drawn_between(at, "share-by-attribution", "places")
    assert [e.proto.anchor for e in part if e.type == "subheader"] == [
        "share-by-attribution",
        "cedb",
    ]
    _table_note, facts, first = [e.value for e in part if e.type == "markdown"][:3]
    homepage, update, licence, dataset = facts.splitlines()
    assert homepage.rstrip() == (
        "Homepage: [https://cybereventsdatabase.org](https://cybereventsdatabase.org)"
    )
    assert update.rstrip() == "Update: Monthly refresh"
    assert licence.rstrip().endswith("/hybrid-tracker/blob/main/docs/permissions.md)")
    assert dataset == (
        "Published in: [sam-bot/europe-hybrid-incidents-nc]"
        "(https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc)"
    )
    assert first == "**What it records.** Cyber events. Leiden is listed."


def test_two_tables_compare_the_dates_and_the_attributions_above_the_sections(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    part = drawn_between(at, "each-source", "eodi")
    tables = [
        [
            [column["label"] for column in columns if "label" in column],
            *convert_arrow_bytes_to_pandas_df(
                e.proto.arrow_data.styler.display_values
            ).values.tolist(),
        ]
        for e in part
        if e.type == "dataframe"
        for columns in [json.loads(e.proto.columns).values()]
    ]
    assert tables == [
        [
            ["Short name", "Day", "Approximate", "Month", "Year"],
            ["EODI", "100%", "0%", "0%", "0%"],
            ["Leiden", "0%", "0%", "100%", "0%"],
        ],
        [
            ["Short name", "Official", "Assessed", "Claimed", "None"],
            ["EODI", "10.0%", "0%", "0%", "90.0%"],
            ["Leiden", "0%", "100%", "0%", "0%"],
        ],
    ]


def test_the_page_shows_the_section_of_eodi_with_its_links_and_its_five_parts(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    drawn = list(page_column(at).children.values())
    anchors = [getattr(element.proto, "anchor", "") for element in drawn]
    start = anchors.index("eodi")
    heading, facts, *parts = drawn[start : start + 7]
    assert heading.value == EODI_SHOWN
    assert "(https://droneobservatory.eu)" in facts.value
    assert "(https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents)" in (
        facts.value
    )
    assert [part.type for part in parts] == ["markdown"] * 5


def test_the_section_of_the_misp_galaxy_links_both_datasets_and_that_of_geonames_none(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    drawn = list(page_column(at).children.values())
    anchors = [getattr(element.proto, "anchor", "") for element in drawn]
    ends = [anchors.index(name) for name in ("geonames", "misp_galaxy", "places")]
    sections = [drawn[start:end] for start, end in pairwise(ends)]
    assert [section[0].value for section in sections] == [
        "GeoNames populated places (cities500)",
        "MISP galaxy, threat-actor cluster",
    ]
    facts_and_five_parts = ["markdown"] * 6
    assert [[element.type for element in section[1:]] for section in sections] == [
        facts_and_five_parts
    ] * 2
    assert [
        re.findall(
            r"\(https://huggingface\.co/datasets/([^)]*)\)",
            " ".join(element.value for element in section),
        )
        for section in sections
    ] == [
        [],
        ["sam-bot/europe-hybrid-incidents", "sam-bot/europe-hybrid-incidents-nc"],
    ]


def test_the_section_of_stanford_says_what_the_gnss_layer_reads_and_links_the_map_page(
    sample_data_dir, monkeypatch, tmp_path
):
    add_context_source(monkeypatch, tmp_path)

    at = open_page(run_app(), "data")

    drawn = list(page_column(at).children.values())
    anchors = [getattr(element.proto, "anchor", "") for element in drawn]
    start = anchors.index("stanford")
    heading, facts, *parts, page_link = drawn[start : start + 8]
    assert heading.value == "Stanford — GNSS interference"
    assert re.findall(r"huggingface\.co/datasets/([^)]*)\)", facts.value) == [
        "sam-bot/europe-hybrid-incidents-nc"
    ]
    assert [part.type for part in parts] == ["markdown"] * 5
    changes = parts[3].value
    layer = changes[changes.index("The GNSS layer of the Geography page") :]
    assert "reads one small file, which each data run computes in advance" in layer
    assert "the share of each cell for each period" in layer
    assert "The layer reads none of them, because the free instance" in layer
    assert "512 MB of memory" in layer
    assert "(https://github.com/tryph0n/hybrid-tracker/issues/80)" in layer
    assert set(
        re.findall(r"\]\(([^)]*)\)", " ".join(part.value for part in parts))
    ) >= {
        "#sources",
        "#known-limits",
        "https://hybrid-tracker.readthedocs.io/en/latest/data-dictionary.html#gnss-interference",
    }
    assert page_link.type == "page_link"
    assert page_link.proto.label == "Geography"
    assert page_link.proto.page_script_hash == calc_hash("map")


def test_the_section_places_says_what_each_source_gives_and_links_the_two_place_blocks(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")

    at = open_page(run_app(), "data")

    part = drawn_between(at, "places", "sources-that-are-not-used")
    text = " ".join(element.value for element in part if element.type == "markdown")
    for statement in (
        "EODI gives the coordinates of an incident",
        "Leiden gives one or more countries or seas, and no town or coordinates.",
        "EODI gives the country with the region, so the event counts in that country.",
        "When EuRepoC or CEDB gives only a region, the event has no country",
        'For an event outside the domain "Air", no source of incidents in use gives a town',
        "the project does not take the place of an event from its title",
        "checked other datasets of incidents and uses none of them",
        f"its latest check is of {formats.day_month_year(data_places.LATEST_CHECK)}",
        'On the Overview page, the part "Place given by the sources"',
        'On the Geography page, the part "Sources with and without coordinates"',
    ):
        assert statement in text
    assert set(re.findall(r"\]\(([^)]*)\)", text)) == {
        "https://droneobservatory.eu/en/methodology#que",
        "https://hybrid-tracker.readthedocs.io/en/latest/data-dictionary.html#columns",
        "https://hybrid-tracker.readthedocs.io/en/latest/sources.html",
        "https://github.com/tryph0n/hybrid-tracker/issues/46",
        "#sources-that-are-not-used",
    }
    assert [
        (e.proto.label, e.proto.page_script_hash) for e in part if e.type == "page_link"
    ] == [
        ("Overview", calc_hash("overview")),
        ("Geography", calc_hash("map")),
    ]


def test_the_data_page_lists_the_sources_that_are_not_used_by_group(sample_data_dir):
    at = open_page(run_app(), "data")

    part = drawn_between(at, "sources-that-are-not-used", "report-an-error")
    assert [e.value for e in part if e.type == "subheader"] == [
        "Waiting for permission",
        "Not used",
    ]
    assert [e.value.to_dict("list") for e in part if e.type == "table"] == [
        group_table(group).to_dict("list") for group in SOURCE_GROUPS
    ]
    text = " ".join(e.value for e in part if e.type == "markdown")
    assert "A source can be added after a written permission." in text
    assert set(re.findall(r"\]\(([^)]*)\)", text)) >= {
        "https://hybrid-tracker.readthedocs.io/en/latest/sources.html",
        "https://hybrid-tracker.readthedocs.io/en/latest/permissions.html",
        "https://hybrid-tracker.readthedocs.io/en/latest/decisions/0008-no-news-pipeline.html",
        "https://github.com/tryph0n/hybrid-tracker/issues/96",
        "https://github.com/tryph0n/hybrid-tracker/issues/96#issuecomment-7220215763",
        "https://github.com/tryph0n/hybrid-tracker/issues/96#issuecomment-7220332986",
    }


def test_the_section_places_counts_the_events_of_each_source_by_place_precision(
    sample_data_dir,
):
    at = open_page(run_app(), "data")

    part = drawn_between(at, "events-by-place-precision", "sources-that-are-not-used")
    assert part[0].value == "Number of events by place precision"
    (table,) = [element for element in part if element.type == "dataframe"]
    assert table.proto.alt == "Number of events of each source at each place precision"
    counts = table.value.astype(object)
    assert counts.where(counts.notna(), None).values.tolist() == [
        ["EODI", 8, 2, None, None, None],
        ["Leiden", None, None, 7, 1, None],
    ]
    note = part[-1].value
    assert 'An event under "Place" can still have a point on the map' in note
    assert "in the GeoNames list" in note


def docs_targets() -> set[str]:
    """The end of each docs address: each page of `docs/`, alone and with each of its anchors."""
    folder = ROOT / "docs"
    pages = [
        path.relative_to(folder).with_suffix("").as_posix()
        for path in folder.rglob("*.md")
    ]
    return {f"{page}.html" for page in pages} | {
        f"{page}.html#{anchor}" for page in pages for anchor in docs_anchors(page)
    }


def test_each_docs_link_of_the_data_page_names_a_page_and_a_heading_of_the_docs(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_every_source(monkeypatch, tmp_path)

    at = open_page(run_app(), "data")

    assert len(sources_table(at).value) == len(SOURCES)
    links = re.findall(rf"{re.escape(DOCS_URL)}([^)\s]*)", " ".join(page_texts(at)))
    assert links
    assert [link for link in links if link not in docs_targets()] == []


def test_the_data_page_names_a_source_only_in_the_parts_that_the_registry_test_reads(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_every_source(monkeypatch, tmp_path)

    at = open_page(run_app(), "data")

    assert texts_not_read(page_texts(at)) == [], (
        "Add the part of the page that gives these texts to `texts_by_part` in "
        "tests/test_data_page_sources.py"
    )


COUNT_FORMATS = {"en": "%,d", "fr": "%'\u202f,d"}
OTHER_NUMBER_FORMATS = {"%d", "%.1f"}


def number_formats(at: AppTest) -> list[tuple[str, str]]:
    """Gives the (column, format) pair of each number or progress column of the page."""
    return [
        (name, column["type_config"]["format"])
        for table in at.dataframe
        for name, column in json.loads(table.proto.columns).items()
        if column.get("type_config", {}).get("type") in {"number", "progress"}
        and "format" in column["type_config"]
    ]


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("url_path", ["overview", "countries", "actors", "data", "map"])
def test_each_count_column_of_a_table_has_the_group_separator_of_the_page_language(
    sample_data_dir, marked_french_catalogue, language, monkeypatch, url_path, lang
):
    quality = quality_table(
        [("2026-11-26T03:00:00+00:00", "eodi", 10382980, 3, 1, "2026-11-24")]
    )
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)
    at = run_app(lang)
    i18n.set_language_provider(lambda: lang)
    at = open_page(at, url_path)
    i18n.set_language_provider(lambda: "en")

    found = number_formats(at)

    assert found
    assert {f for _, f in found} <= {COUNT_FORMATS[lang], *OTHER_NUMBER_FORMATS}
    assert COUNT_FORMATS[lang] in {f for _, f in found}


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_count_columns_of_the_data_page_follow_the_page_language(
    sample_data_dir, marked_french_catalogue, language, monkeypatch, lang
):
    quality = quality_table(
        [("2026-11-26T03:00:00+00:00", "eodi", 10382980, 3, 1, "2026-11-24")]
    )
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)
    at = run_app(lang)
    i18n.set_language_provider(lambda: lang)
    at = open_page(at, "data")
    i18n.set_language_provider(lambda: "en")

    formats_of = {
        column: json.loads(table.proto.columns)[column]["type_config"]["format"]
        for table, columns in [
            (table_with(at, "Sources", {"Short name", "Licence"}), ["Rows"]),
            (
                table_with(at, "Freshness", {"Newest event"}),
                ["Rows", "Added", "Removed"],
            ),
            (table_with(at, "Filters", {"Rows left"}), ["Rows left"]),
        ]
        for column in columns
    }
    assert set(formats_of.values()) == {COUNT_FORMATS[lang]}


def test_the_overview_paragraph_is_the_shared_sentence_and_warning_then_the_pointer_to_the_filters(
    default_page,
):
    assert [
        m.value for m in default_page.markdown if str(PROJECT_SENTENCE) in m.value
    ] == [f"{PROJECT_SENTENCE} {WARNING} Use the filters."]


def test_the_overview_timeline_note_names_the_data_and_method_page(default_page):
    assert "(see the Sources table on the Data and method page)" in captions(
        default_page
    )


def test_empty_selection_stops_with_a_message(sample_data_dir):
    at = run_app()
    at.multiselect(key="sources").set_value([]).run()
    assert not at.exception
    assert at.info[0].value == "No incident matches these filters."
    assert drawn_after_the_message(at) == []
    assert not at.metric
    assert not at.expander
    assert not page_links(at)
    assert footer_links(at) == FOOTER_LINKS
    assert f"revision {REVISION[:7]} of {REVISION_DATE}" in footer_line(at)


def test_country_filter_restricts_kpi_and_bar(sample_data_dir):
    at = run_app()
    at.multiselect(key="countries").set_value(["DE"]).run()
    assert not at.exception
    assert metrics(at)["Countries affected"] == "1"
    assert "not counted here" not in countries_help(at)
    open_page(at, "map")
    assert chart(at, -1).data[1].locations == ("DE",)


def countries_help(at: AppTest) -> str:
    return next(m.help for m in at.metric if m.label.endswith("Countries affected"))


def test_counts_by_country_keep_the_european_list_only(sample_data_dir):
    at = run_app()
    assert "United States" in at.multiselect(key="countries").options
    help_text = countries_help(at)
    assert help_text.endswith("not counted here: Ukraine (1), United States (1).")
    assert "decision record" not in help_text
    open_page(at, "map")
    assert set(chart(at, -1).data[0].locations).isdisjoint({"USA", "UKR"})
    assert "states of the European list only" in captions(at)
    table = incident_table(at)
    row = table[table["country_names"].str.contains("United States")]
    assert len(row) == 1
    assert "Ukraine" in row.iloc[0]["country_names"]


def test_country_filter_on_a_state_outside_the_list_counts_nothing(sample_data_dir):
    at = run_app()
    at.multiselect(key="countries").set_value(["US"]).run()
    assert not at.exception
    assert metrics(at)["Countries affected"] == "0"
    assert countries_help(at).endswith(
        "The Countries filter selects states outside the list, "
        "not counted here: United States (1)."
    )
    open_page(at, "map")
    assert len(chart(at, -1).data[1].locations) == 0


def test_a_place_of_three_incidents_and_four_singles_draw_seven_points(
    sample_data_dir,
):
    share_places(3)
    assert len(marker_counts(chart(run_map(), 0))) == 7


def place_selector(at: AppTest):
    return next(
        box for box in at.selectbox if box.label.startswith("List the incidents of")
    )


def test_the_selector_lists_the_place_of_three_incidents_once_and_shows_its_incidents(
    sample_data_dir,
):
    share_places(3)
    eodi = read_events("eodi")
    first_three = expected_events(eodi[eodi["lat"].notna()]).head(3)
    at = run_map()
    selector = place_selector(at)
    assert len(selector.options) == 1
    assert selector.format_func(0).endswith("(3)")
    assert selector.value is None
    assert not [t for t in at.dataframe if "status_label" in t.value.columns]

    selector.select_index(0).run()

    assert not at.exception
    table = table_with(at, "chosen place", {"status_label"}).value
    assert sorted(table["title"]) == sorted(first_three["title"])
    assert len(table) == 3
    chosen = table_with(at, "chosen place", {"status_label"}).proto
    assert not chosen.column_order
    assert not json.loads(str(chosen.columns))["date"].get("pinned")


def bordered_blocks(root) -> list:
    """The bordered blocks under a block, outermost first."""
    found = []

    def walk(block):
        for child in block.children.values():
            if hasattr(child, "children"):
                if child.type == "flex_container" and child.proto.flex_container.border:
                    found.append(child)
                walk(child)

    walk(root)
    return found


def test_the_place_selector_and_its_table_sit_under_the_card_of_the_points_map(
    sample_data_dir,
):
    share_places(3)
    at = run_map()
    place_selector(at).select_index(0).run()
    assert not at.exception
    assert table_with(at, "chosen place", {"status_label"})
    card = next(
        block
        for block in bordered_blocks(at.main)
        if block.children[0].value.endswith("incidents at a place")
    )
    assert any(item.type == "plotly_chart" for item in card.children.values())
    for kind in ("selectbox", "dataframe"):
        found = ancestors_of(at, kind)
        assert found
        assert not any("border" in parents for parents in found)


def test_the_card_of_the_points_map_holds_its_heading_and_the_message_when_no_incident_has_a_point(
    sample_data_dir,
):
    at = run_map()
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert not at.exception
    card = next(
        block
        for block in bordered_blocks(at.main)
        if block.children[0].value.startswith("0 incidents at a place")
    )
    kinds = [item.type for item in card.children.values()]
    assert kinds == ["subheader", "info"]
    assert "None of the selected incidents has coordinates" in card.children[1].value


def test_the_selector_names_a_place_by_its_newest_place_text_and_adds_the_point_to_a_repeat():
    def place(lat, titles_places):
        frame = pd.DataFrame(
            {"place": [p for p in titles_places]},
        )
        return where.Place(lat=lat, lon=1.0, incidents=frame, domain_counts={})

    found = [
        place(50.0, ["Brogel", "Hasselt"]),
        place(51.0, ["Brogel", None]),
        place(52.0, [None, None]),
        place(53.0, ["Brogel", "Brogel"]),
    ]

    assert where.place_labels(found) == [
        "Brogel (2), 50.0, 1.0",
        "Brogel (2), 51.0, 1.0",
        "52.0, 1.0 (2)",
        "Brogel (2), 53.0, 1.0",
    ]


def test_the_marker_counts_add_up_to_the_located_incidents_after_a_domain_filter(
    sample_data_dir,
):
    link_incidents()
    at = run_map()
    at.multiselect(key="domains").set_value(["espionage"]).run()
    located = int(re.search(r"(\d+) at a place", captions(at))[1])
    assert located == 2
    assert sum(marker_counts(chart(at, 0))) == located


def hover_values(at: AppTest, label: str) -> list:
    return [fields[label] for fields in single_hovers(at)]


def test_the_table_and_the_hover_show_the_drone_presence(sample_data_dir):
    row = read_events("eodi").set_index("event_id").loc["eodi:EODI-2025-00112"]
    assert (row["event_status"], row["drone_presence"]) == ("confirmed", "ruled_out")
    at = run_app()
    line = line_of(at, VILNIUS_TITLE)
    assert line["status_label"] == "Confirmed"
    assert line["drone_presence_label"] == "Ruled out"
    assert "Drone presence" in str(incidents_table(at).proto.columns)
    table = incident_table(at)
    assert {"Ruled out", "Confirmed", "Not confirmed"} <= set(
        table["drone_presence_label"]
    )
    assert (table["drone_presence_label"] == "").any()
    open_page(at, "map")
    assert "Drone presence:" in " ".join(hovers(at))
    hovered = set(hover_values(at, "Drone presence"))
    assert {"Ruled out", "Confirmed"} <= hovered
    assert not {"nan", "None"} & {str(value) for value in hovered}


def test_the_app_shows_an_empty_drone_presence_when_the_table_has_no_column(
    sample_data_dir, monkeypatch, tmp_path, downloads
):
    def fetch_old_table(revision):
        path = tmp_path / "old.parquet"
        read_all_events().drop(columns="drone_presence").to_parquet(path)
        return path, REVISION, REVISION_DATE

    monkeypatch.setattr(hub, "fetch", fetch_old_table)
    at = run_app()
    assert set(incident_table(at)["drone_presence_label"]) == {""}
    rows = csv_of(downloads)
    open_page(at, "map")
    assert set(hover_values(at, "Drone presence")) == {""}
    assert "drone_presence" in rows.columns
    assert rows["drone_presence"].isna().all()


MONTH_NOTE = "Some dates are known to the month or year only"


LAST_YEAR = "12m"
STOPPED = "No incident matches these filters."
EVERY_SOURCE = list(OPEN_SOURCES)


def month_notes(at: AppTest) -> list[str]:
    return [caption.value for caption in at.caption if MONTH_NOTE in caption.value]


def sources_named(notes: list[str]) -> set[str]:
    shown = {"eodi": EODI_SHOWN, "leiden": LEIDEN_SHOWN}
    return {name for name in OPEN_SOURCES if shown[name] in " ".join(notes)}


def month_note_page(monkeypatch, period, sources):
    st.cache_resource.clear()
    set_today(monkeypatch, "2026-12-02")
    at = run_app()
    at.selectbox(key="period").set_value(period).run()
    at.multiselect(key="sources").set_value(sources).run()
    assert not at.exception
    return at


def test_the_month_note_stays_when_the_period_removes_those_events(
    sample_data_dir, monkeypatch
):
    at = month_note_page(monkeypatch, "30d", EVERY_SOURCE)

    assert sources_named(month_notes(at)) == {"leiden"}
    assert STOPPED in info_texts(at)


def test_the_month_note_reads_the_rows_of_the_selected_sources_only(
    sample_data_dir, monkeypatch
):
    at = month_note_page(monkeypatch, LAST_YEAR, ["eodi"])

    assert month_notes(at) == []


@pytest.mark.parametrize("domain", ["espionage", "air"])
def test_adding_a_domain_back_selects_its_categories_again(
    sample_data_dir, domain, caplog
):
    importlib.reload(policies)
    caplog.set_level(logging.WARNING, logger=policies.__name__)
    at = run_app()
    before = incident_count(at)
    at.multiselect(key="domains").set_value([d for d in DOMAINS if d != domain]).run()
    assert not at.exception
    assert at.multiselect(key="categories").value == filter_query.categories_of(
        [d for d in DOMAINS if d != domain]
    )
    at.multiselect(key="domains").set_value(DOMAINS).run()
    assert not at.exception
    assert at.multiselect(key="categories").value == list(CATEGORY_DOMAINS)
    assert incident_count(at) == before
    open_page(at, "map")
    assert not any("has coordinates" in text for text in info_texts(at))
    assert {trace.name for trace in chart(at, 0).data} == {"Air"}
    assert "also had its value set via the Session State API" not in caplog.text


def test_two_domain_changes_select_the_categories_of_the_chosen_domains(
    sample_data_dir,
):
    at = run_app()
    at.multiselect(key="domains").set_value(["air", "violence"]).run()
    at.multiselect(key="domains").set_value(["air", "sabotage"]).run()
    assert not at.exception
    categories = at.multiselect(key="categories")
    assert categories.value == filter_query.categories_of(["air", "sabotage"])
    assert len(categories.options) == 6


def test_narrowed_categories_survive_a_change_of_another_filter(sample_data_dir):
    at = run_app()
    at.multiselect(key="categories").set_value(["airspace_incursion"]).run()
    at.selectbox(key="period").set_value("12m").run()
    assert not at.exception
    assert at.multiselect(key="categories").value == ["airspace_incursion"]


def test_where_text_follows_the_sources_and_domain_filters(sample_data_dir):
    at = run_map()
    at.multiselect(key="sources").set_value(["eodi"]).run()
    assert not at.exception
    text = captions(at)
    assert f"Sources with coordinates: {EODI_SHOWN}." in text
    assert "Sources with no coordinates" not in text
    assert (
        "10 incidents: 8 at a place (map), 2 in a country only (bars), "
        "0 at sea only" in text
    )
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert not at.exception
    info = at.info[0].value
    assert f"Sources with no coordinates: {LEIDEN_SHOWN}." in info
    assert EODI_SHOWN not in info
    assert (
        "8 incidents: 0 at a place, 7 in a country only (bars), "
        "1 at sea only" in captions(at)
    )
    assert len(at.get("plotly_chart")) == 2
    assert not any("OpenStreetMap" in text for text in captions(at))
    at.multiselect(key="sources").set_value(["eodi", "leiden"]).run()
    at.multiselect(key="domains").set_value(["sabotage"]).run()
    assert not at.exception
    info = at.info[0].value
    assert f"Sources with no coordinates: {LEIDEN_SHOWN}." in info
    assert EODI_SHOWN not in info
    assert "a country and no coordinates" not in info
    assert "Countries view" not in info
    assert (
        "1 incident: 0 at a place, 1 in a country only (bars), "
        "0 at sea only" in captions(at)
    )
    assert bar_segments(bars_chart(at)) == {("Bulgaria", "Sabotage"): (1, 0)}


FOOTER_LINKS = [
    ("Data and method", "data", ":material/dataset:"),
    ("Credits", "credits", ":material/copyright:"),
    ("About", "about", ":material/info:"),
    ("Data and privacy", "privacy", ":material/shield:"),
    (
        "Report an error",
        "https://github.com/tryph0n/hybrid-tracker/issues/new?template=data-error.yml",
        ":material/flag:",
    ),
    (
        "Source code",
        "https://github.com/tryph0n/hybrid-tracker",
        ":material/code:",
    ),
    (
        "Documentation",
        "https://hybrid-tracker.readthedocs.io",
        ":material/description:",
    ),
]
"""The links of the footer in order: label, target and icon."""


def footer_leaves(at: AppTest) -> list:
    """The elements of the footer: the divider and what follows it."""
    leaves = main_leaves(at)
    return leaves[len(page_leaves(at)) :]


def footer_links(at: AppTest) -> list[tuple[str, str, str]]:
    """The label, the target and the icon of each link of the footer."""
    return [
        (leaf.proto.label, leaf.proto.page, leaf.proto.icon)
        for leaf in footer_leaves(at)
        if leaf.type == "page_link"
    ]


def footer_line(at: AppTest) -> str:
    """The data line of the footer, a caption or, for a notice, a paragraph."""
    return footer_leaves(at)[-1].value


def test_footer_gives_the_revision_and_its_date(sample_data_dir):
    at = run_app()
    footer = footer_leaves(at)[-1]
    assert footer.type == "caption"
    assert hub.REPO_ID in footer.value
    assert f"revision {REVISION[:7]} of {REVISION_DATE}" in footer.value
    assert "snapshot" not in footer.value


def test_the_page_draws_in_one_centred_column_of_1440_px(sample_data_dir):
    at = open_page(run_app(), "overview")

    (outer,) = at.main.children.values()
    assert outer.proto.flex_container.align == Block.FlexContainer.ALIGN_CENTER
    (column,) = outer.children.values()
    assert column.proto.width_config.pixel_width == 1440
    assert column.proto.id.endswith("-page")
    drawn = [element.type for element in column.children.values()]
    assert "title" in drawn


@pytest.mark.parametrize("path", PAGE_PATHS)
def test_every_page_ends_with_the_one_divider_and_the_footer_links_with_no_query(
    sample_data_dir, path
):
    at = open_page(run_app(), path)

    assert [element.type for element in page_column(at).children.values()][-3:] == [
        "divider",
        "flex_container",
        "caption",
    ]
    assert len(at.divider) == 1
    assert footer_links(at) == FOOTER_LINKS
    pages = [leaf for leaf in footer_leaves(at) if leaf.type == "page_link"]
    assert [leaf.query_string for leaf in pages[:3]] == ["", "", ""]


def test_the_footer_data_line_gives_the_refresh_the_version_and_the_licences(
    sample_data_dir,
):
    at = open_page(run_app(), "map")

    line = footer_line(at)
    assert "Refresh time unknown" in line
    assert f"Version {tracker.__version__}." in line
    assert line.endswith("Code: Apache 2.0. Data: CC BY 4.0 and CC BY-NC 4.0.")


def test_the_overview_footer_leaves_out_the_refresh_line_that_its_figures_show(
    sample_data_dir,
):
    at = run_app()

    assert "Refresh time" not in footer_line(at)
    assert sum("Refresh time" in c.value for c in at.caption) == 1


def test_the_revision_variable_gives_the_revision_read(
    sample_data_dir, hub_fetches, monkeypatch
):
    monkeypatch.setenv(hub.REVISION_VARIABLE, "v2.1.0")
    run_app()
    assert hub_fetches == ["v2.1.0"]


BROGEL_TITLE = (
    "Possible drones fly over Beauvechain military base and other locations in Belgium"
)
VILNIUS_TITLE = "Vilnius airport closure due to suspected balloons"
VILNIUS_EODI = "eodi:EODI-2025-00112"
BROGEL_EODI = "eodi:EODI-2025-00017"
LINKS = {"leiden:V": VILNIUS_EODI, "leiden:K": BROGEL_EODI}
LEIDEN_ONLY = {
    "leiden:V": "Leiden title of the Vilnius incident",
    "leiden:K": "Leiden title of the Brogel incident",
}


def link_incidents(**changes):
    """Write the samples with two incidents that both sources record.

    Vilnius: EODI dismisses it and gives an end date, Leiden confirms it.
    Brogel: EODI says `air` and Belgium, Leiden says `espionage`, Belgium and
    Sweden. `changes` maps an `event_id` to the fields to set on that row.
    """
    eodi, leiden = (read_events(name) for name in OPEN_SOURCES)
    for table in (eodi, leiden):
        for column in ("date", "end_date"):
            stamps = pd.to_datetime(table[column])
            table[column] = stamps.dt.strftime("%Y-%m-%d").astype(object)
    template = leiden.iloc[0].to_dict() | {
        "countries": "BE",
        "geo_precision": "country",
        "domain": "espionage",
        "category": "reconnaissance",
        "event_status": "confirmed",
        "actors": "RU",
        "attribution": "assessed",
    }
    added = [
        template
        | {
            "event_id": "leiden:V",
            "date": "2025-10-01",
            "end_date": "2025-12-31",
            "countries": "LT",
            "title": LEIDEN_ONLY["leiden:V"],
        },
        template
        | {
            "event_id": "leiden:K",
            "date": "2025-11-01",
            "countries": "BE;SE",
            "title": LEIDEN_ONLY["leiden:K"],
        },
    ]
    leiden = pd.concat([leiden, pd.DataFrame(added)], ignore_index=True)
    eodi.loc[eodi["event_id"] == VILNIUS_EODI, "end_date"] = "2025-10-05"
    eodi.loc[eodi["event_id"] == VILNIUS_EODI, "event_status"] = "dismissed"
    both = pd.concat([eodi, leiden], ignore_index=True)
    both["cluster_id"] = both["event_id"].map(LINKS).fillna(both["event_id"])
    both["n_sources"] = both.groupby("cluster_id")["source"].transform("nunique")
    both["is_canonical"] = both["source"] == "eodi"
    for event_id, fields in changes.items():
        for column, value in fields.items():
            both.loc[both["event_id"] == event_id, column] = value
    for name in OPEN_SOURCES:
        both[both["source"] == name].to_csv(events_path(name), index=False)


CC_BY_FILE = "hybrid_incidents_cc_by.csv"
CC_BY_NC_FILE = "hybrid_incidents_cc_by_nc.csv"


@dataclasses.dataclass(frozen=True)
class Download:
    """A button that the app gave to `st.download_button`."""

    file_name: str
    data: Callable[[], str]
    disabled: bool


class Downloads(list):
    """The buttons that the app gave, latest last."""

    def latest(self, file_name: str) -> Download:
        """The latest button with this file name."""
        return [item for item in self if item.file_name == file_name][-1]


@pytest.fixture
def downloads(monkeypatch):
    """The download buttons that the app drew, latest last.

    Each holds the `data` callable, which the app must not call itself.
    """
    given = Downloads()

    def record(label, data, file_name=None, disabled=False, **kwargs):
        given.append(Download(file_name, data, disabled))
        return False

    monkeypatch.setattr(
        st, "download_button", create_autospec(st.download_button, side_effect=record)
    )
    return given


def csv_of(downloads, file_name: str = CC_BY_NC_FILE) -> pd.DataFrame:
    """The rows of the latest file with this name (default: the CC BY-NC file)."""
    return read_csv(io.StringIO(downloads.latest(file_name).data()))


def table_with(at: AppTest, name: str, columns: set[str]):
    """The one table element of the page that has all these column ids.

    The ids are read from the value, not from the labels of the proto: the
    labels follow the language, the ids do not.
    """
    found = [t for t in at.dataframe if columns <= set(t.value.columns)]
    assert len(found) == 1, (
        f"the {name} table: {len(found)} tables of the page have the columns "
        f"{sorted(columns)}, expected 1"
    )
    return found[0]


def incidents_table(at: AppTest):
    """The Incidents table: opens the Incidents page first, as the table is only there."""
    if at._page_hash != calc_hash("events"):
        open_page(at, "events")
    return table_with(at, "Incidents", {"status_label"})


def sources_table(at: AppTest):
    """The Sources table: opens the Data and method page first, as it is only there."""
    if at._page_hash != calc_hash("data"):
        open_page(at, "data")
    return table_with(at, "Sources", {"Short name", "Licence"})


def records_table(at: AppTest):
    """The table "What each source records": opens the Data and method page first."""
    if at._page_hash != calc_hash("data"):
        open_page(at, "data")
    return table_with(at, "What each source records", {"Short name", "cyber"})


def draw_tables(count: int) -> None:
    import pandas as pd
    import streamlit as st

    for _ in range(count):
        st.dataframe(pd.DataFrame({"status_label": ["x"], "other": [1]}))


@pytest.mark.parametrize("count", [0, 2], ids=["no table", "two tables"])
def test_a_table_lookup_fails_with_the_table_name_and_the_match_count(count):
    at = AppTest.from_function(draw_tables, args=(count,)).run()

    with pytest.raises(AssertionError, match=rf"the Incidents table: {count} tables"):
        table_with(at, "Incidents", {"status_label"})


def incident_table(at: AppTest) -> pd.DataFrame:
    return incidents_table(at).value.astype(str)


def line_of(at: AppTest, title: str) -> dict:
    table = incident_table(at)
    found = table[table["title"] == title]
    assert len(found) == 1, title
    return found.iloc[0].to_dict()


def app_state(at: AppTest, downloads: list | None = None) -> dict:
    """Figures, charts, table values, captions and CSV that a filter can change.

    It reads the Overview page, the Geography page, then the Incidents page, where the
    session stays.
    """
    open_page(at, "overview")
    state = {
        "figures": metrics(at),
        "incidents": incident_count(at),
        "charts": [item.proto.spec for item in at.get("plotly_chart")],
        "texts": captions(at) + " ".join(info_texts(at)),
    }
    open_page(at, "map")
    state |= {
        "map_charts": [item.proto.spec for item in at.get("plotly_chart")],
        "map_texts": captions(at) + " ".join(info_texts(at)),
    }
    open_page(at, "events")
    return state | {
        "table": incident_table(at).to_dict("list") if at.dataframe else None,
        "columns": str(incidents_table(at).proto.columns) if at.dataframe else None,
        "links": (
            incidents_table(at).value.filter(like="link_").to_dict("list")
            if at.dataframe
            else None
        ),
        "incidents_texts": captions(at) + " ".join(info_texts(at)),
        "csv": ([item.data() for item in downloads[-2:]] if downloads else None),
    }


def test_one_line_for_each_incident(sample_data_dir, downloads):
    link_incidents()
    at = run_app()
    assert incident_count(at) == 18
    assert len(incident_table(at)) == 18
    assert csv_of(downloads)["cluster_id"].nunique() == 18


def test_the_line_of_two_sources_shows_the_value_of_each(sample_data_dir):
    link_incidents()
    line = line_of(run_app(), BROGEL_TITLE)
    assert line["domain_label"] == "Air (EODI); Espionage (Leiden)"
    assert line["category_label"] == (
        "Drone overflight (EODI); Reconnaissance (Leiden)"
    )
    assert line["status_label"] == "Reported, not confirmed (EODI); Confirmed (Leiden)"
    assert line["drone_presence_label"] == "Not confirmed (EODI); — (Leiden)"
    assert line["attribution_label"] == (
        "No attribution in the source (EODI); "
        f"{ATTRIBUTION_LABELS['assessed']} (Leiden)"
    )
    assert line["actor_names"] == "— (EODI); Russian Federation (Leiden)"
    assert line["country_names"] == "Belgium (EODI); Belgium, Sweden (Leiden)"


def test_the_countries_filter_shows_the_countries_of_each_source(sample_data_dir):
    link_incidents()
    at = run_app()
    at.multiselect(key="countries").set_value(["SE"]).run()
    assert not at.exception
    assert line_of(at, BROGEL_TITLE)["country_names"] == (
        "Belgium (EODI); Belgium, Sweden (Leiden)"
    )
    open_page(at, "overview")
    assert metrics(at)["Countries affected"] == "1"
    assert incident_count(at) == 1


def test_the_download_holds_the_rows_in_scope_of_the_listed_incidents(
    sample_data_dir, downloads
):
    link_incidents()
    at = open_page(run_app(), "events")
    rows = csv_of(downloads)
    assert list(rows.columns) == PUBLISHED_COLUMNS
    brogel = rows[rows["cluster_id"] == BROGEL_EODI].set_index("source")
    assert brogel.loc["eodi", "domain"] == "air"
    assert brogel.loc["leiden", "domain"] == "espionage"
    assert brogel.loc["leiden", "countries"] == "BE;SE"
    at.multiselect(key="domains").set_value(["espionage"]).run()
    rows = csv_of(downloads)
    assert set(rows["cluster_id"]) == {BROGEL_EODI, VILNIUS_EODI, "leiden:002"}
    assert len(rows[rows["cluster_id"] == VILNIUS_EODI]) == 2
    at.multiselect(key="domains").set_value(DOMAINS).run()
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert set(csv_of(downloads)["source"]) == {"leiden"}


JOINED_EODI = "eodi:EODI-2025-00001"


def serve_with_eurepoc(monkeypatch, tmp_path):
    """Serve the linked samples and the Eurepoc rows, one of them in an EODI cluster.

    The published table holds the rows of both licence families, as the NonCommercial
    dataset does, and `n_sources` counts every row of a cluster.
    """
    link_incidents()
    eurepoc = read_events("eurepoc")
    eurepoc = eurepoc.assign(
        cluster_id=eurepoc["event_id"], n_sources=1, is_canonical=True
    )
    events = pd.concat([read_all_events(), eurepoc], ignore_index=True)
    joined = events["event_id"] == "eurepoc:3908"
    events.loc[joined, ["cluster_id", "is_canonical"]] = [JOINED_EODI, False]
    events["n_sources"] = events.groupby("cluster_id")["source"].transform("nunique")
    path = tmp_path / "with-eurepoc.parquet"
    events.to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, REVISION, REVISION_DATE))


def incidents_with(at: AppTest, sources: list[str]) -> AppTest:
    """The Incidents page with these sources selected."""
    at.multiselect(key="sources").set_value(sources).run()
    assert not at.exception
    return open_page(at, "events")


def credit_texts(at: AppTest) -> list[str]:
    return [m.value for m in at.markdown if m.value.startswith(":small[Credits of")]


def test_the_two_downloads_hold_the_rows_of_their_licence(
    sample_data_dir, downloads, monkeypatch, tmp_path
):
    serve_with_eurepoc(monkeypatch, tmp_path)
    incidents_with(run_app(), ["eodi", "eurepoc"])

    cc_by = csv_of(downloads, CC_BY_FILE)
    cc_by_nc = csv_of(downloads)
    assert list(cc_by.columns) == PUBLISHED_COLUMNS
    assert set(cc_by["source"]) == {"eodi"}
    assert set(cc_by_nc["source"]) == {"eodi", "eurepoc"}
    assert set(cc_by["event_id"]) == set(
        cc_by_nc.loc[cc_by_nc["source"] != "eurepoc", "event_id"]
    )
    assert set(cc_by["cluster_id"]) <= set(cc_by["event_id"])
    assert "eurepoc:3908" in set(cc_by_nc["event_id"])
    mixed = cc_by["cluster_id"] == JOINED_EODI
    assert list(cc_by.loc[mixed, "n_sources"]) == [1]
    both = cc_by_nc["cluster_id"] == JOINED_EODI
    assert list(cc_by_nc.loc[both, "n_sources"]) == [2, 2]
    two_open = cc_by["cluster_id"] == BROGEL_EODI
    assert list(cc_by.loc[two_open, "n_sources"]) == [2]


def test_a_search_narrows_both_downloads_to_the_incidents_listed(
    sample_data_dir, downloads, monkeypatch, tmp_path
):
    serve_with_eurepoc(monkeypatch, tmp_path)
    at = incidents_with(run_app(), ["eodi", "leiden", "eurepoc"])
    at.text_input(key="search").set_value("Hacking Group GoldenJackal").run()

    assert set(csv_of(downloads, CC_BY_FILE)["event_id"]) == {JOINED_EODI}


def test_the_credits_under_each_button_name_the_sources_of_its_file_only(
    sample_data_dir, downloads, monkeypatch, tmp_path
):
    serve_with_eurepoc(monkeypatch, tmp_path)
    at = incidents_with(run_app(), ["eodi", "eurepoc"])

    by, by_nc = credit_texts(at)
    assert by.startswith(":small[Credits of the CC BY file:]")
    assert by_nc.startswith(":small[Credits of the CC BY-NC file:]")
    for text in (by, by_nc):
        for reference in REFERENCES.values():
            assert reference.citation in text
        assert SOURCES["leiden"].citation not in text
        assert SOURCES["cedb"].citation not in text
    assert SOURCES["eurepoc"].citation not in by
    assert SOURCES["eurepoc"].citation in by_nc
    assert SOURCES["eodi"].citation in by
    assert SOURCES["eodi"].citation in by_nc


def test_the_cc_by_button_is_disabled_with_a_caption_when_only_nc_rows_are_listed(
    sample_data_dir, downloads, monkeypatch, tmp_path
):
    serve_with_eurepoc(monkeypatch, tmp_path)
    at = incidents_with(run_app(), ["eurepoc"])

    assert downloads.latest(CC_BY_FILE).disabled
    assert not downloads.latest(CC_BY_NC_FILE).disabled
    texts = [e.value for e in at.main if e.type in ("caption", "markdown")]
    after = texts[texts.index("No row of the selection comes from a CC BY source.") + 1]
    assert after.startswith(":small[Credits of the CC BY-NC file:]")
    assert len(credit_texts(at)) == 1
    at = incidents_with(at, ["eodi", "eurepoc"])
    assert not downloads.latest(CC_BY_FILE).disabled
    assert "No row of the selection comes from a CC BY source." not in [
        c.value for c in at.caption
    ]
    assert len(credit_texts(at)) == 2


def test_the_overview_lists_the_five_latest_incidents_newest_first_with_no_download(
    sample_data_dir, downloads
):
    at = run_app()

    table = table_with(at, "latest incidents", {"date", "title", "country_names"})
    dates = list(table.value["date"])
    assert len(dates) == 5
    assert dates == sorted(dates, reverse=True)
    assert list(table.value.columns) == [
        "date",
        "title",
        "country_names",
        "domain_label",
    ]
    assert not table.proto.column_order
    assert json.loads(str(table.proto.columns))["date"]["pinned"] is False
    assert max(dates) == read_all_events()["date"].max()
    assert downloads == []


def test_the_incidents_page_lists_as_many_lines_as_the_overview_counts_incidents(
    sample_data_dir,
):
    link_incidents()
    at = run_app()
    at.multiselect(key="domains").set_value(["espionage"]).run()

    incidents = app_state(at)["incidents"]

    assert incidents < 18
    assert len(incident_table(at)) == incidents


SEARCH_PLACE = "Zzyzx"


def search_page(text: str) -> AppTest:
    """The Incidents page of the linked incidents, with `text` in the search box.

    Brogel has two sources: only the place of the Leiden row holds `Zzyzx`.
    """
    link_incidents(**{"leiden:K": {"place": SEARCH_PLACE}})
    at = open_page(run_app(), "events")
    at.text_input(key="search").set_value(text).run()
    assert not at.exception
    return at


def test_a_word_in_the_place_of_the_second_source_keeps_the_incident(
    sample_data_dir, downloads
):
    at = search_page("zzyzx")

    assert list(incident_table(at)["title"]) == [BROGEL_TITLE]
    assert set(csv_of(downloads)["cluster_id"]) == {BROGEL_EODI}
    assert set(csv_of(downloads)["source"]) == {"eodi", "leiden"}


def test_a_search_that_matches_nothing_shows_no_table_and_no_download(
    sample_data_dir, downloads
):
    link_incidents()
    at = open_page(run_app(), "events")
    built = len(downloads)
    at.text_input(key="search").set_value("no title or place has this").run()

    assert not at.exception
    assert at.info[0].value == "No incident matches this search and this place."
    assert drawn_after_the_message(at) == []
    assert not at.dataframe
    assert len(downloads) == built
    at.text_input(key="search").set_value("").run()
    assert len(incident_table(at)) == 18
    assert len(downloads) > built


def test_a_link_with_a_search_fills_the_box_and_the_address_keeps_the_text(
    sample_data_dir, downloads
):
    link_incidents(**{"leiden:K": {"place": SEARCH_PLACE}})
    at = AppTest.from_file(str(APP), default_timeout=30)
    at._page_hash = calc_hash("events")
    at.query_params["search"] = SEARCH_PLACE
    at.run()
    assert not at.exception

    assert at.text_input(key="search").value == SEARCH_PLACE
    assert at.segmented_control(key="where").value == "all"
    assert list(incident_table(at)["title"]) == [BROGEL_TITLE]
    assert at.query_params["search"] == SEARCH_PLACE
    at.text_input(key="search").set_value("").run()
    assert "search" not in at.query_params
    at.text_input(key="search").set_value(SEARCH_PLACE).run()
    at.text_input(key="search").set_value("   ").run()
    assert "search" not in at.query_params


def test_the_search_stays_after_a_switch_to_another_page_and_back(
    sample_data_dir, downloads
):
    link_incidents(**{"leiden:K": {"place": SEARCH_PLACE}})
    at = open_page(run_app(), "events")
    at.text_input(key="search").set_value(SEARCH_PLACE).run()

    at = open_page(open_page(at, "overview"), "events")

    assert at.text_input(key="search").value == SEARCH_PLACE
    assert list(incident_table(at)["title"]) == [BROGEL_TITLE]
    assert at.query_params["search"] == SEARCH_PLACE


def test_the_incidents_table_marks_an_approximate_date_and_its_end_date_and_says_what_the_mark_means(
    sample_data_dir,
):
    link_incidents(**{VILNIUS_EODI: {"date_precision": "approximate"}})
    at = run_app()

    vilnius = line_of(at, VILNIUS_TITLE)

    assert vilnius["date"] == "2025-10-04~"
    assert vilnius["end_date"] == "2025-10-05~"
    columns = json.loads(incidents_table(at).proto.columns)
    assert "approximate" in columns["date"]["help"]
    assert columns["end_date"]["help"] == columns["date"]["help"]
    assert "" in incidents_table(at).value["end_date"].tolist()
    assert "None" not in str(incidents_table(at).value["end_date"].tolist())


def incidents_at(**address: str) -> AppTest:
    """The Incidents page opened from an address that holds these parameters."""
    at = AppTest.from_file(str(APP), default_timeout=30)
    for key, value in address.items():
        at.query_params[key] = value
    at._page_hash = calc_hash("events")
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


@pytest.mark.parametrize(
    ("code", "count"), [("all", 18), ("located", 8), ("country", 9), ("none", 1)]
)
def test_a_place_in_the_address_lists_the_incidents_of_that_part_of_the_split_line(
    sample_data_dir, downloads, code, count
):
    at = incidents_at(where=code)

    assert at.segmented_control(key="where").value == code
    assert len(incident_table(at)) == count
    assert len(csv_of(downloads)) == count
    assert at.query_params["where"] == code


def test_the_choice_with_no_country_says_at_sea_only_when_no_incident_is_left_with_no_country(
    sample_data_dir,
):
    at = incidents_at(countries="DE")

    assert at.segmented_control(key="where").format_func("none") == "At sea only"


def test_the_choice_with_no_country_holds_the_one_incident_at_sea(
    sample_data_dir, downloads
):
    at = incidents_at(where="none")

    assert at.segmented_control(key="where").format_func("none") == "At sea only"
    table = incident_table(at)
    assert len(table) == 1
    assert "Sea" in table.iloc[0]["place"]
    rows = csv_of(downloads)
    assert rows[["lat", "lon"]].isna().all().all()
    assert (rows["countries"].fillna("") == "").all()


@pytest.mark.parametrize("address", ["bogus", ""])
def test_an_unknown_or_empty_place_opens_all_and_the_address_says_so(
    sample_data_dir, address
):
    at = incidents_at(where=address)

    assert at.segmented_control(key="where").value == "all"
    assert at.query_params["where"] == "all"
    assert len(incident_table(at)) == 18


FILTER_KEYS = [
    "period",
    "sources",
    "domains",
    "categories",
    "actors",
    "attributions",
    "statuses",
    "countries",
]


def sidebar_filters(at: AppTest) -> list:
    """The eight filter widgets of the sidebar, in the order of FILTER_KEYS."""
    return [
        at.selectbox(key="period"),
        *(at.multiselect(key=key) for key in FILTER_KEYS[1:]),
    ]


def filters_caption(at: AppTest) -> list[str]:
    return [c.value for c in at.sidebar.caption if "does not use" in c.value]


@pytest.mark.parametrize("page", ["data", "credits", "about"])
def test_a_page_with_no_filter_draws_them_disabled_and_keeps_their_values(
    sample_data_dir, page
):
    at = incidents_at(sources="eodi", period="12m")
    on_incidents = (
        [widget.value for widget in sidebar_filters(at)],
        len(incident_table(at)),
    )
    assert filters_caption(at) == []
    assert not any(widget.disabled for widget in sidebar_filters(at))

    open_page(at, page)

    assert filters_caption(at) == ["This page does not use the filters"]
    assert all(widget.disabled for widget in sidebar_filters(at))
    assert at.button(key="reset_filters").disabled
    assert [c.value for c in at.sidebar.caption] == [
        "This page does not use the filters"
    ]

    open_page(at, "events")

    assert (
        [widget.value for widget in sidebar_filters(at)],
        len(incident_table(at)),
    ) == on_incidents
    assert filters_caption(at) == []
    assert not any(widget.disabled for widget in sidebar_filters(at))
    assert not at.button(key="reset_filters").disabled


@pytest.mark.parametrize("page", ["data", "credits", "about"])
def test_a_page_with_no_filter_does_not_show_the_period_note(
    sample_data_dir, monkeypatch, page
):
    set_today(monkeypatch, "2026-12-02")
    at = incidents_at(period="30d")
    assert len(month_notes(at)) == 1

    assert month_notes(open_page(at, page)) == []


def test_the_sources_filter_names_the_short_name_column_in_its_help(
    sample_data_dir,
):
    at = incidents_at()

    assert "Short name" in at.multiselect(key="sources").help


def test_the_place_and_the_search_stay_after_a_switch_to_another_page_and_back(
    sample_data_dir, downloads
):
    at = incidents_at(where="country")
    at.text_input(key="search").set_value("Moldova").run()
    shown = incident_table(at)
    assert len(shown) == 1

    at = open_page(open_page(at, "overview"), "events")

    assert at.segmented_control(key="where").value == "country"
    assert at.text_input(key="search").value == "Moldova"
    assert incident_table(at).equals(shown)
    assert at.query_params["where"] == "country"
    assert at.query_params["search"] == "Moldova"


def test_the_address_wins_over_the_place_of_the_last_visit(sample_data_dir):
    at = incidents_at(where="country")
    at.text_input(key="search").set_value("Moldova").run()
    open_page(at, "overview")
    open_address(at, calc_hash("events"), "where=located")

    assert at.segmented_control(key="where").value == "located"
    assert at.text_input(key="search").value == ""
    assert len(incident_table(at)) == 8


def test_the_all_tile_of_the_map_opens_the_full_list_after_a_visit_with_a_search_and_a_place(
    sample_data_dir,
):
    at = incidents_at(where="country")
    at.text_input(key="search").set_value("Moldova").run()
    open_page(at, "map")
    (_, _, query_string) = tiles_of(at)[0]
    assert query_string == "where=all"
    open_address(at, calc_hash("events"), query_string)

    assert at.segmented_control(key="where").value == "all"
    assert at.text_input(key="search").value == ""
    assert len(incident_table(at)) == incident_count_of_split_line() == 18


def incident_count_of_split_line() -> int:
    totals = [
        int(match.group(1).replace(",", ""))
        for md in map_at().markdown
        if (match := re.match(r"([\d,]+) incidents?: ", md.value))
    ]
    assert len(totals) == 1, totals
    return totals[0]


def test_a_search_and_a_place_that_leave_no_incident_show_a_message_with_no_table(
    sample_data_dir, downloads
):
    at = incidents_at(where="none", search="Vilnius")

    assert at.info[0].value == "No incident matches this search and this place."
    assert not at.dataframe


SIX_COLUMNS = [
    "date",
    "country_names",
    "title",
    "status_label",
    "attribution_label",
    "attributed_by_label",
]


@pytest.mark.parametrize(
    ("code", "shown"),
    [
        ("all", SIX_COLUMNS),
        ("none", [*SIX_COLUMNS[:2], "place", *SIX_COLUMNS[2:]]),
    ],
)
def test_the_incidents_table_shows_six_columns_and_place_after_country_with_a_place_choice(
    sample_data_dir, code, shown
):
    table = incidents_table(incidents_at(where=code))

    assert list(table.proto.column_order) == shown
    assert json.loads(str(table.proto.columns))["date"]["pinned"] is True


def test_the_hidden_columns_of_the_incidents_table_stay_in_the_data_with_their_labels(
    sample_data_dir,
):
    table = incidents_table(incidents_at())
    columns = list(table.value.columns)
    labels = json.loads(str(table.proto.columns))

    assert columns[:12] == [
        "date",
        "end_date",
        "country_names",
        "place",
        "domain_label",
        "category_label",
        "title",
        "status_label",
        "drone_presence_label",
        "attribution_label",
        "actor_names",
        "attributed_by_label",
    ]
    assert all(name.startswith("link_") for name in columns[12:])
    assert labels["domain_label"]["label"] == "Domain"
    assert labels["end_date"]["label"] == "End date"


def test_the_incidents_page_title_is_in_the_language_of_the_session(
    sample_data_dir, labels_catalogue
):
    french = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    open_page(french, "events")
    i18n.set_language_provider(lambda: "en")
    english = open_page(run_app(), "events")

    assert [title.value for title in french.title] == ["Signalements"]
    assert [title.value for title in english.title] == ["Incidents"]


def test_the_incidents_table_shows_an_empty_cell_not_none(sample_data_dir):
    at = open_page(run_app(), "events")

    proto = incidents_table(at).proto
    assert proto.HasField("placeholder")
    assert proto.placeholder == ""


def test_the_incidents_page_says_that_no_incident_matches_the_filters_and_stops(
    sample_data_dir, downloads
):
    at = run_app()
    at.multiselect(key="sources").set_value([]).run()
    open_page(at, "events")
    assert [title.value for title in at.title] == ["Incidents"]

    assert at.info[0].value == STOPPED
    assert drawn_after_the_message(at) == []
    assert not at.dataframe
    assert not at.text_input
    assert downloads == []


def test_an_incident_in_two_domains_has_one_marker_with_the_colour_of_several_domains(
    sample_data_dir,
):
    link_incidents()
    at = run_map()
    eodi = read_events("eodi").set_index("event_id")
    place = (eodi.loc[BROGEL_EODI, "lat"], eodi.loc[BROGEL_EODI, "lon"])
    markers = {
        trace.name: point
        for trace in chart(at, 0).data
        for point in zip(decoded(trace.lat), decoded(trace.lon), strict=True)
        if point == place
    }
    assert markers == {"Several domains": place}
    assert "Domain: Air, Espionage" in hover_text(at)


def test_last_30_days_tests_the_date_of_the_line(sample_data_dir, monkeypatch):
    set_today(monkeypatch, "2026-12-02")
    link_incidents(
        **{BROGEL_EODI: {"date": "2026-11-27"}, "leiden:K": {"date": "2026-08-24"}}
    )
    at = run_app()
    assert metrics(at)["Last 30 days"] == "1"
    at.selectbox(key="period").set_value("90d").run()
    assert not at.exception
    assert metrics(at)["Last 30 days"] == "1"


def test_the_period_filter_tests_the_date_of_the_line(sample_data_dir, monkeypatch):
    set_today(monkeypatch, "2026-12-02")
    link_incidents(
        **{BROGEL_EODI: {"date": "2025-07-20"}, "leiden:K": {"date": "2026-11-27"}}
    )
    at = run_app()
    at.selectbox(key="period").set_value("12m").run()
    assert not at.exception
    assert BROGEL_TITLE not in set(incident_table(at)["title"])
    at.selectbox(key="period").set_value("all").run()
    assert BROGEL_TITLE in set(incident_table(at)["title"])


@pytest.mark.parametrize(
    ("key", "changed"),
    [
        ("period", "12m"),
        ("sources", ["leiden"]),
        ("domains", ["espionage"]),
        ("categories", ["reconnaissance"]),
        ("actors", ["RU"]),
        ("attributions", ["assessed"]),
        ("statuses", ["unconfirmed"]),
        ("countries", ["SE"]),
    ],
)
def test_a_change_of_a_filter_and_its_undo_restore_the_whole_state(
    sample_data_dir, downloads, key, changed
):
    link_incidents()
    at = run_app()
    before = app_state(at, downloads)
    widget = at.selectbox(key=key) if key == "period" else at.multiselect(key=key)
    original = widget.value
    widget.set_value(changed).run()
    assert not at.exception
    assert app_state(at, downloads) != before, key
    widget = at.selectbox(key=key) if key == "period" else at.multiselect(key=key)
    widget.set_value(original).run()
    assert not at.exception
    assert app_state(at, downloads) == before


def link_columns(at: AppTest) -> dict[str, str]:
    """The link columns of the table, by column id, with their headers."""
    columns = json.loads(str(incidents_table(at).proto.columns))
    return {
        name: config["label"]
        for name, config in columns.items()
        if name.startswith("link_")
    }


def links_of(at: AppTest, title: str) -> dict[str, object]:
    table = incidents_table(at).value
    row = table[table["title"] == title].iloc[0]
    return {name: row[name] for name in link_columns(at)}


def test_the_table_has_a_link_column_for_each_selected_source(sample_data_dir):
    link_incidents()
    at = run_app()
    rows = read_all_events().set_index("event_id")
    assert "url" not in incidents_table(at).value.columns
    assert link_columns(at) == {"link_eodi": "EODI", "link_leiden": "Leiden"}
    assert list(incidents_table(at).value.columns)[-2:] == ["link_eodi", "link_leiden"]
    assert links_of(at, BROGEL_TITLE) == {
        "link_eodi": rows.loc[BROGEL_EODI, "url"],
        "link_leiden": rows.loc["leiden:K", "url"],
    }
    hanover = "Drones over Hanover airport force flight diversions"
    assert links_of(at, hanover) == {
        "link_eodi": rows.loc["eodi:EODI-2025-00001", "url"],
        "link_leiden": "",
    }
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert not at.exception
    assert link_columns(at) == {"link_leiden": "Leiden"}
    assert links_of(at, LEIDEN_ONLY["leiden:K"]) == {
        "link_leiden": rows.loc["leiden:K", "url"]
    }
    at.multiselect(key="sources").set_value(["eodi"]).run()
    assert not at.exception
    assert link_columns(at) == {"link_eodi": "EODI"}
    assert links_of(at, BROGEL_TITLE) == {"link_eodi": rows.loc[BROGEL_EODI, "url"]}


def quality_rows(**dates):
    """Quality rows of two runs: the older run has dates that must not show."""
    rows = [
        {
            "run_at": "2026-11-25T03:00:00+00:00",
            "source": name,
            "downloaded_at": "2026-11-25T02:00:00+00:00",
            "updated_by_source": "2026-11-01",
        }
        for name in OPEN_SOURCES
    ]
    rows += [
        {"run_at": "2026-11-26T03:00:00+00:00", "source": name} | values
        for name, values in dates.items()
    ]
    return pd.DataFrame(rows)


def test_sources_show_the_two_dates_and_blank_cells(sample_data_dir, monkeypatch):
    quality = quality_rows(
        eodi={
            "downloaded_at": "2026-11-26T02:15:42.123456+00:00",
            "updated_by_source": "2026-11-20T08:30:15Z",
        },
        leiden={
            "downloaded_at": "2026-11-26T02:16:00+01:00",
            "updated_by_source": None,
        },
    )
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)
    at = run_app()
    frame = sources_table(at).value
    table = frame.set_index("Source")
    assert list(frame.columns[:7]) == [
        "Short name",
        "Source",
        "Update",
        "Rows",
        "Downloaded",
        "Updated by source",
        "From text",
    ]
    eodi, leiden = SOURCES["eodi"].title, SOURCES["leiden"].title
    assert table.loc[eodi, "Downloaded"] == "2026-11-26 02:15 UTC"
    assert table.loc[eodi, "Updated by source"] == "2026-11-20 08:30 UTC"
    assert table.loc[leiden, "Downloaded"] == "2026-11-26 01:16 UTC"
    assert table.loc[leiden, "Updated by source"] == ""
    assert table.loc[eodi, "Update"] == "Daily refresh"
    assert "None" not in table.astype(str).to_string()


def publish_with_sources(monkeypatch, tmp_path, *names):
    """Serve the open samples and the samples of these sources."""
    frames = [read_all_events(), *(read_events(name) for name in names)]
    path = tmp_path / "with-sources.parquet"
    pd.concat(frames, ignore_index=True).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, REVISION, REVISION_DATE))


def publish_every_source(monkeypatch, tmp_path) -> None:
    """Serve the samples of every source of events, and the days of each context source."""
    others = [name for name in EVENT_SOURCES if name not in OPEN_SOURCES]
    publish_with_sources(monkeypatch, tmp_path, *others)
    days = (date(2026, 10, 30), date(2026, 11, 3))
    monkeypatch.setattr(
        hub, "read_context", lambda commit: dict.fromkeys(CONTEXT_TABLES, days)
    )


def publish_with_cedb(monkeypatch, tmp_path, day=None):
    """Serve the open samples and the CEDB samples, optionally all dated `day`."""
    cedb = read_events("cedb")
    if day is not None:
        cedb["date"] = day
        cedb["date_precision"] = "day"
    path = tmp_path / "with-cedb.parquet"
    pd.concat([read_all_events(), cedb], ignore_index=True).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, REVISION, REVISION_DATE))


def test_the_update_column_tells_the_update_mode_of_a_source(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_cedb(monkeypatch, tmp_path)
    table = sources_table(run_app()).value.set_index("Source")
    assert table.loc[SOURCES["cedb"].title, "Update"] == "Monthly refresh"


def test_the_records_table_follows_the_sources_table_and_formats_its_counts(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")
    add_context_source(monkeypatch, tmp_path)
    at = open_page(run_app(), "data")
    sources = sources_table(at).value.dropna(subset=["Rows"]).reset_index(drop=True)
    records = records_table(at).value

    assert records["Short name"].tolist() == sources["Short name"].tolist()
    assert not set(records["Short name"]) & {"Stanford", "EUvsDisinfo"}
    assert records[["From text", "To text"]].equals(sources[["From text", "To text"]])
    shown = json.loads(records_table(at).proto.columns)
    assert shown["cyber"]["type_config"]["format"] == "%,d"
    assert shown["maritime"]["label"] == "Maritime"


def test_a_filter_changes_no_cell_of_the_records_table(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb")
    at = run_app()
    before = records_table(at).value
    open_page(at, "overview")
    at.multiselect(key="sources").set_value(["eodi"]).run()
    after = records_table(at).value

    assert after.equals(before)


def last_30_tile(at):
    tile = next(m for m in at.metric if m.label == "Last 30 days")
    return tile.value, tile.delta, tile.help


def test_last_30_days_leaves_out_a_source_that_publishes_with_a_delay(
    sample_data_dir, monkeypatch, tmp_path
):
    set_today(monkeypatch, "2026-12-02")
    recent = (utc_today() - pd.Timedelta(days=5)).strftime("%Y-%m-%d")
    link_incidents(**{BROGEL_EODI: {"date": recent}})
    publish_with_cedb(
        monkeypatch,
        tmp_path,
        (utc_today() - pd.Timedelta(days=45)).strftime("%Y-%m-%d"),
    )
    at = run_app()
    value, delta, help_text = last_30_tile(at)
    assert (value, delta) == ("1", "1")
    assert SOURCES["cedb"].short_name in help_text
    at.multiselect(key="sources").set_value(["eodi", "leiden"]).run()
    assert last_30_tile(at)[:2] == (value, delta)


def last_30_note(at):
    """The captions of the page that name the sources of the figure "Last 30 days"."""
    return [
        c.value
        for c in at.caption
        if c.value.endswith(" only") or c.value.startswith("No selected source")
    ]


@pytest.mark.parametrize("url_path", ["overview", "countries"])
@pytest.mark.parametrize(
    ("sources", "expected"),
    [
        pytest.param(None, ["EODI only"], id="one-of-two-sources-is-counted"),
        pytest.param(["eodi"], [], id="every-selected-source-is-counted"),
        pytest.param(
            ["leiden"],
            [
                "No selected source is counted: each one publishes with a delay or has stopped."
            ],
            id="no-selected-source-is-counted",
        ),
    ],
)
def test_the_last_30_days_tile_names_the_sources_it_counts_outside_its_help(
    sample_data_dir, url_path, sources, expected
):
    at = open_page(run_app(), url_path)
    if sources:
        at.multiselect(key="sources").set_value(sources).run()

    assert last_30_note(at) == expected


@pytest.mark.parametrize("url_path", ["overview", "countries"])
def test_the_french_last_30_days_tile_names_its_sources_with_the_real_catalogue(
    sample_data_dir, real_french_catalogue, language, url_path
):
    at = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    at = open_page(at, url_path)
    i18n.set_language_provider(lambda: "en")

    assert "EODI seulement" in [c.value for c in at.caption]


def drop_source(name: str) -> None:
    """Publish no row of source `name`."""
    read_events(name).iloc[0:0].to_csv(events_path(name), index=False)


def test_a_source_with_no_published_row_is_not_named(sample_data_dir):
    drop_source("leiden")
    at = run_app()
    assert at.multiselect(key="sources").options == ["EODI"]
    assert at.multiselect(key="sources").value == ["eodi"]
    assert list(sources_table(at).value["Source"]) == [SOURCES["eodi"].title]
    assert link_columns(at) == {"link_eodi": "EODI"}
    credits_entries = credit_entries(open_page(at, "credits"))
    assert len(credits_entries) == 3
    credits_text = " ".join(credits_entries)
    assert SOURCES["eodi"].citation in credits_text
    assert SOURCES["leiden"].citation not in credits_text


def serve_at(monkeypatch, name: str, day: int, files: dict[str, bytes]) -> None:
    """Make source `name` download `files` on day `day` of the test run."""
    now = pd.Timestamp("2026-03-05 10:00:00", tz="UTC") + pd.Timedelta(days=day)
    monkeypatch.setattr(clock, "utc_now", lambda: now)
    monkeypatch.setattr(
        SOURCES[name].adapter,
        "extract",
        lambda: [
            Payload(name, file, content, f"https://e/{file}", 200)
            for file, content in files.items()
        ],
    )


def test_a_source_that_keeps_its_last_data_shows_the_dates_of_its_accepted_download(
    tmp_path, monkeypatch
):
    store = Store(LocalBackend(tmp_path / "store"))
    store.save(
        Payload("geonames", geonames.FILE_NAME, geonames_archive(), geonames.URL, 200)
    )
    actors_file = (FIXTURES / "misp_threat_actor.json").read_bytes()
    store.save(Payload(actors.SOURCE, actors.FILE_NAME, actors_file, actors.URL, 200))
    curation = tmp_path / "curation"
    curation.mkdir()
    for name in ("merges.csv", "splits.csv"):
        (curation / name).write_text("event_id_a,event_id_b,reason\n")
    (curation / "actors.csv").write_text(",".join(actors.CURATION_COLUMNS) + "\n")
    good = recorded_payloads("leiden")
    version = json.loads(good["version.json"])
    version["data"]["releaseTime"] = "2026-03-06T08:00:00Z"
    malformed = {
        "eventdata.xlsx": b"malformed",
        "version.json": json.dumps(version).encode(),
    }
    for name, files in (("leiden", good), ("eodi", recorded_payloads("eodi"))):
        serve_at(monkeypatch, name, 0, files)
        ingest.ingest(name, store)
    serve_at(monkeypatch, "leiden", 1, malformed)
    with pytest.raises(zipfile.BadZipFile):
        ingest.ingest("leiden", store)
    serve_at(monkeypatch, "eodi", 1, recorded_payloads("eodi"))
    ingest.ingest("eodi", store)
    build.build(store, tmp_path / "out", curation_dir=curation)
    quality.run(store, tmp_path / "out")
    family = tmp_path / "out" / "open"
    published = pd.read_parquet(family / "events.parquet")
    monkeypatch.setattr(
        hub, "fetch", lambda revision: (family / "events.parquet", REVISION, "")
    )
    monkeypatch.setattr(
        hub, "fetch_quality", lambda commit: pd.read_parquet(family / "quality.parquet")
    )
    at = run_app()
    table = sources_table(at).value.set_index("Source")
    open_page(at, "overview")
    leiden = table.loc[SOURCES["leiden"].title]
    assert leiden["Rows"] == (published["source"] == "leiden").sum() > 0
    assert leiden["Downloaded"] == "2026-03-05 10:00 UTC"
    assert leiden["Updated by source"] == "2026-01-13 14:22 UTC"
    assert table.loc[SOURCES["eodi"].title, "Downloaded"] == "2026-03-06 10:00 UTC"
    assert f"revision {REVISION[:7]}. " in at.caption[-1].value


def test_the_split_line_and_the_line_under_the_map(map_page):
    at = map_page
    assert split_line_of(at) == (
        "18 incidents: 8 at a place (map), 9 in a country only (bars), 1 at sea only"
    )
    assert sum(marker_counts(chart(at, 0))) == 8


def hover_text(at):
    return " ".join(hovers(at)).replace("<br>", " ")


def test_the_hover_says_where_the_point_comes_from(sample_data_dir):
    before = hover_text(run_map())
    assert "Point: Coordinates from the source" in before
    assert "Town centre" not in before
    eodi = read_events("eodi")
    located = eodi[eodi["lat"].notna()]
    eodi.loc[located.index[0], "geo_precision"] = "place"
    eodi.to_csv(events_path("eodi"), index=False)
    st.cache_resource.clear()
    assert "Point: Town centre (GeoNames) of the place that the source names" in (
        hover_text(run_map())
    )


HATCH_KEY = "Hatched: also names other countries"
BARS_TITLE = "incidents in a country only (no point on the map)"
BARS_LIMIT = (
    "Incidents with a country and no point on the map, states of the European "
    "list only. An incident counts once in each country, in each domain that "
    "its sources give it for that country."
)
ALL_INCIDENTS_COLUMN = "All incidents of the country"
NO_POINT_COLUMN = "No point, all domains"
BAR_DOMAINS = ["Air", "Sabotage", "Violence", "Information"]
SHOWN_BAR_DOMAINS = ["Air", "Sabotage", "Information"]
"""The domains of the 15 countries that the bars draw by default: Violence is in the other four."""


def bars_chart(at: AppTest):
    for index in range(len(at.get("plotly_chart"))):
        fig = chart(at, index)
        if any(trace.name == HATCH_KEY for trace in fig.data):
            return fig
    return None


def bar_segments(fig) -> dict[tuple[str, str], tuple[int, int]]:
    """Solid and hatched count of each (country, domain) segment of the bars."""
    found: dict[tuple[str, str], list[int]] = {}
    for trace in fig.data:
        if trace.name not in BAR_DOMAINS or not trace.x:
            continue
        for count, country in zip(trace.x, trace.y):
            if count:
                pair = found.setdefault((country, trace.name), [0, 0])
                pair[1 if trace.marker.pattern.shape else 0] += int(count)
    return {key: (solid, hatched) for key, (solid, hatched) in found.items()}


def bar_totals(fig) -> dict[str, str]:
    """The text at the end of each bar, by country."""
    (trace,) = [t for t in fig.data if t.text is not None]
    return dict(zip(trace.y, trace.text))


def bars_table(at: AppTest) -> pd.DataFrame:
    """The table under the card of the bars."""
    (table,) = at.dataframe
    return table.value


def bars_toggles(at: AppTest):
    return [t for t in at.toggle if t.key == where.BARS_ALL_KEY]


def bars_title(at: AppTest) -> list[str]:
    return [m.value for m in at.subheader if "in a country only (no point" in m.value]


def test_the_bars_count_the_incidents_in_a_country_only(map_page):
    at = map_page
    fig = bars_chart(at)
    found = bar_segments(fig)
    assert {key: found[key] for key in found if key[0] == "Latvia"} == {
        ("Latvia", "Air"): (0, 1),
        ("Latvia", "Information"): (0, 1),
    }
    assert bars_title(at) == [f"9 {BARS_TITLE}"]
    text = captions(at)
    assert BARS_LIMIT in text
    assert "The bars add up to 20, more than the 9 incidents." in text
    assert "not counted here: Ukraine (1), United States (1)." in text
    germany = next(
        trace.customdata[list(trace.y).index("Germany")]
        for trace in fig.data
        if trace.name == "Information" and trace.marker.pattern.shape
    )
    assert "3 incidents: 0 name only Germany, 3 also name other countries" in germany
    assert "4 of these 9 incidents name several countries" in text
    assert fig.layout.xaxis.type != "log"
    assert fig.layout.xaxis.rangemode == "tozero"
    assert fig.layout.xaxis.title.text == "Incidents"
    assert list(fig.layout.yaxis.categoryarray[:5]) == [
        "Germany",
        "Bulgaria",
        "Latvia",
        "Poland",
        "Austria",
    ]
    assert fig.layout.yaxis.autorange == "reversed"


def test_the_points_map_comes_before_the_bars_and_the_next_header(map_page):
    at = map_page
    elements = page_nodes(at)
    where = next(
        n
        for n, element in enumerate(elements)
        if element.type == "header" and element.value == "Where"
    )
    section = elements[where + 1 :]
    kinds = [
        element.label if element.type == "expander" else element.type
        for element in section
    ]
    assert not at.columns
    incidents_links = [
        item
        for item in page_links(at)
        if item.proto.page_script_hash == calc_hash("events")
    ]
    assert len(incidents_links) == 5
    assert kinds == [
        "markdown",
        *WHERE_TILE_KINDS,
        "flex_container",
        "subheader",
        "plotly_chart",
        "markdown",
        "caption",
        "page_link",
        "Markers and legend",
        "markdown",
        "markdown",
        "markdown",
        "Sources with and without coordinates",
        "markdown",
        "markdown",
        "flex_container",
        "subheader",
        "toggle",
        "plotly_chart",
        "markdown",
        "caption",
        "space",
        "dataframe",
        "flex_container",
        "header",
        "plotly_chart",
        "markdown",
        "page_link",
    ]
    assert section[23].value == "8 incidents at a place"
    assert "approximate" in section[26].value
    assert section[36].value == f"9 {BARS_TITLE}"
    assert section[39].value.startswith(BARS_LIMIT)
    assert section[44].value == "Incidents per country"
    assert [s.key for s in at.segmented_control if s.key != "language"] == []
    assert len(at.get("plotly_chart")) == 3
    assert section[25].value.startswith(
        ":small[[OpenFreeMap](https://openfreemap.org) "
    )
    map_figure = pio.from_json(section[24].proto.spec)
    assert pio.from_json(section[38].proto.spec) == bars_chart(at)
    assert any(trace.type == "scattermap" for trace in map_figure.data)
    assert all(trace.type != "bar" for trace in map_figure.data)
    assert pio.from_json(section[45].proto.spec).data[0].type == "choropleth"


def test_the_countries_map_gives_the_url_of_the_map_file_not_its_shapes(map_page):
    from tracker.display.charts import COUNTRY_MAP

    specs = [pio.from_json(item.proto.spec) for item in map_page.get("plotly_chart")]
    figure = next(fig for fig in specs if fig.data[0].type == "choropleth")

    assert [trace.geojson for trace in figure.data] == [
        f"/app/static/{COUNTRY_MAP['file']}"
    ] * 2


def test_only_the_countries_map_gets_the_outline_url_in_its_config(map_page):
    items = map_page.get("plotly_chart")
    urls = {
        pio.from_json(item.proto.spec).data[0].type: json.loads(item.proto.config).get(
            "topojsonURL"
        )
        for item in items
    }

    assert urls["choropleth"].startswith("/app/static/topojson-")
    assert [url for kind, url in urls.items() if kind != "choropleth"] == [None] * (
        len(urls) - 1
    )


def test_the_bars_legend_has_one_entry_for_each_domain_and_the_hatch_key_ignores_clicks(
    map_page,
):
    fig = bars_chart(map_page)
    bars = [trace for trace in fig.data if trace.type == "bar"]
    entries = [trace.name for trace in bars if trace.showlegend is not False]
    assert entries == [*SHOWN_BAR_DOMAINS, HATCH_KEY]
    traces = {
        domain: [
            (trace.showlegend, bool(trace.marker.pattern.shape), trace.legendgroup)
            for trace in bars
            if trace.name == domain
        ]
        for domain in SHOWN_BAR_DOMAINS
    }
    assert traces == {
        domain: [(True, False, domain), (False, True, domain)]
        for domain in SHOWN_BAR_DOMAINS
    }
    key = next(trace for trace in bars if trace.name == HATCH_KEY)
    assert key.legend == "legend2"
    assert key.legendgroup is None
    assert fig.layout.legend2.itemclick is False
    assert fig.layout.legend2.itemdoubleclick is False
    assert fig.layout.legend.itemclick is None


def test_the_all_incidents_column_and_the_map_hover_give_the_same_count_of_a_country(
    map_page,
):
    table = bars_table(map_page).set_index("Country")
    hovers = dict(
        zip(
            chart(map_page, -1).data[1].locations, chart(map_page, -1).data[1].hovertext
        )
    )

    germany = hovers["DE"]
    all_incidents = table.loc["Germany", ALL_INCIDENTS_COLUMN]
    assert all_incidents >= table.loc["Germany", NO_POINT_COLUMN]
    assert germany.startswith(f"Germany<br>{all_incidents} incident")
    assert germany.endswith(
        f", {table.loc['Germany', NO_POINT_COLUMN]} with no point on the map"
    )


def test_the_caption_of_the_bars_links_the_table_of_all_the_incidents(map_page):
    assert (
        "The bars count only the incidents with no point on the map. The table "
        "gives, next to them, all the incidents of each country, as the "
        "countries map counts them." in captions(map_page)
    )


def test_the_table_under_the_bars_lists_the_bars_in_their_order_with_the_same_counts(
    map_page,
):
    fig = bars_chart(map_page)
    table = bars_table(map_page)
    countries = list(fig.layout.yaxis.categoryarray)
    assert list(table["Country"]) == countries
    assert [str(n) for n in table[NO_POINT_COLUMN]] == [
        bar_totals(fig)[c] for c in countries
    ]
    germany = table[table["Country"] == "Germany"].iloc[0]
    assert (germany[NO_POINT_COLUMN], germany["Information"]) == (3, 3)
    assert pd.isna(germany["Air"])
    assert (
        "An empty cell means no incident. "
        "When the table is wider than the page, scroll it sideways to see every domain."
        in captions(map_page)
    )
    assert list(table.columns) == [
        "Country",
        ALL_INCIDENTS_COLUMN,
        NO_POINT_COLUMN,
        *SHOWN_BAR_DOMAINS,
    ]
    (shown,) = map_page.dataframe
    assert shown.proto.HasField("placeholder") and shown.proto.placeholder == ""
    config = json.loads(shown.proto.columns)
    assert config["Country"]["pinned"] is True
    assert {config[name]["type_config"]["format"] for name in table.columns[1:]} == {
        "%,d"
    }


def test_the_toggle_shows_every_country_in_the_chart_and_the_table_and_back(
    sample_data_dir,
):
    at = run_map()
    (toggle,) = bars_toggles(at)
    assert toggle.label == "Show all 19 countries"
    assert toggle.value is False
    top = list(bars_chart(at).layout.yaxis.categoryarray)
    before = (bar_totals(bars_chart(at)), bars_table(at))
    assert len(top) == 15
    assert list(before[1]["Country"]) == top
    toggle.set_value(True).run()
    assert not at.exception
    everything = list(bars_chart(at).layout.yaxis.categoryarray)
    assert len(everything) == 19
    assert everything[:15] == top
    assert list(bars_table(at)["Country"]) == everything
    assert "The bars add up to 24, more than the 9 incidents." in captions(at)
    bars_toggles(at)[0].set_value(False).run()
    assert bar_totals(bars_chart(at)) == before[0]
    assert bars_table(at).equals(before[1])
    assert "The bars add up to 20, more than the 9 incidents." in captions(at)


def test_each_segment_has_the_colour_of_its_domain_in_each_theme(sample_data_dir):
    colours = {}
    for theme in ["light", "dark"]:
        at = AppTest.from_file(str(APP), default_timeout=30)
        at.context["theme"] = theme
        at.run()
        open_page(at, "map")
        traces = [t for t in bars_chart(at).data if t.name in SHOWN_BAR_DOMAINS]
        assert len(traces) == 2 * len(SHOWN_BAR_DOMAINS)
        colours[theme] = {t.name: t.marker.color for t in traces}
        assert len(set(colours[theme].values())) == len(SHOWN_BAR_DOMAINS)
        assert len({t.marker.line.color for t in traces}) == 1
        for trace in traces:
            assert trace.marker.color == colours[theme][trace.name]
            if trace.marker.pattern.shape:
                assert trace.marker.pattern.bgcolor == trace.marker.color
                assert trace.marker.pattern.fgcolor == trace.marker.line.color
    for domain in SHOWN_BAR_DOMAINS:
        assert colours["light"][domain] != colours["dark"][domain]


def map_and_credit(at: AppTest):
    """The points map figure and the element right after it."""
    elements = list(at.main)
    (n,) = [
        n
        for n, element in enumerate(elements)
        if element.type == "plotly_chart"
        and any(
            trace.type == "scattermap"
            for trace in pio.from_json(element.proto.spec).data
        )
    ]
    return pio.from_json(elements[n].proto.spec), elements[n + 1]


def test_the_points_map_follows_the_theme_of_the_session(sample_data_dir):
    credit = (
        ":small[[OpenFreeMap](https://openfreemap.org) "
        "[© OpenMapTiles](https://openmaptiles.org/) "
        "[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)]"
    )
    for theme in ["light", "dark"]:
        at = AppTest.from_file(str(APP), default_timeout=30)
        at.context["theme"] = theme
        at.run()
        open_page(at, "map")
        map_figure, caption = map_and_credit(at)
        colours = config_theme(theme == "dark").colors
        assert map_figure.data
        colours["Several domains"] = config_theme(theme == "dark").ink
        for trace in map_figure.data:
            assert trace.marker.color == colours[trace.name]
            assert trace.marker.opacity == 0.85
            assert trace.textfont.family == "Noto Sans Bold"
        assert caption.type == "markdown"
        assert caption.value == credit


@pytest.mark.parametrize("language_code", ["en", "fr"])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_points_map_gets_the_style_file_of_its_theme_and_language(
    sample_data_dir, marked_french_catalogue, language, theme, language_code
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.context["theme"] = theme
    at.query_params["lang"] = language_code
    at.run()
    i18n.set_language_provider(lambda: language_code)
    open_page(at, "map")
    map_figure, _ = map_and_credit(at)
    file = read_files()[theme][language_code]
    assert map_figure.layout.map.style == f"/app/static/{file}"
    assert file.startswith(f"basemap-{theme}-{language_code}-")


def test_a_static_file_url_takes_the_base_path_of_the_server(monkeypatch):
    monkeypatch.setattr(
        st, "get_option", {"server.baseUrlPath": "/tracker/"}.__getitem__
    )

    assert where.static_file_url("f.json") == "/tracker/app/static/f.json"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_credit_marks_the_openstreetmap_text_and_keeps_the_link_targets(
    sample_data_dir, marked_french_catalogue, language, theme
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.context["theme"] = theme
    at.query_params["lang"] = "fr"
    at.run()
    i18n.set_language_provider(lambda: "fr")
    open_page(at, "map")
    _, caption = map_and_credit(at)
    assert caption.value == (
        ":small[[OpenFreeMap](https://openfreemap.org) "
        "[© OpenMapTiles](https://openmaptiles.org/) "
        "[[fr] © OpenStreetMap contributors](https://www.openstreetmap.org/copyright)]"
    )


def test_the_bars_follow_the_countries_filter(sample_data_dir):
    at = run_map()
    default_height = bars_chart(at).layout.height
    at.multiselect(key="countries").set_value(["DE"]).run()
    assert not at.exception
    assert bar_segments(bars_chart(at)) == {("Germany", "Information"): (0, 3)}
    assert bar_totals(bars_chart(at)) == {"Germany": "3"}
    assert list(bars_table(at)["Country"]) == ["Germany"]
    assert bars_chart(at).layout.height < default_height
    assert "The bars add up" not in captions(at)
    assert (
        "4 incidents: 1 at a place (map), 3 in a country only (bars), "
        "0 at sea only" in captions(at)
    )
    assert "At sea only" not in captions(at)
    at.multiselect(key="countries").set_value(["US"]).run()
    assert not at.exception
    text = captions(at)
    assert "1 incident: 0 at a place, 1 in a country only, 0 at sea only" in text
    assert bars_title(at) == [f"1 {BARS_TITLE.replace('incidents', 'incident')}"]
    assert bars_chart(at) is None
    assert not at.dataframe
    assert not bars_toggles(at)
    assert BARS_LIMIT in text
    assert "United States (1)" in text
    assert "Ukraine" not in text
    assert "name several countries" not in text


def test_with_no_incident_in_a_country_only_the_page_has_no_bars_and_no_column(
    sample_data_dir,
):
    at = run_map()
    at.multiselect(key="domains").set_value(["espionage"]).run()
    assert not at.exception
    assert "1 incident: 0 at a place, 0 in a country only, 1 at sea only" in captions(
        at
    )
    assert "on no map" not in at.info[0].value
    assert not bars_title(at)
    assert bars_chart(at) is None
    assert not at.dataframe
    assert not bars_toggles(at)
    assert BARS_LIMIT not in captions(at)
    assert len(at.get("plotly_chart")) == 1
    assert not at.columns


def add_incidents_with_no_country():
    """Add a second incident at sea and one with no country and an empty place."""
    leiden = read_events("leiden")
    sea = leiden[leiden["geo_precision"] == "sea"].iloc[0]
    sea_too = sea.to_dict() | {
        "event_id": "leiden:S2",
        "date": "2025-03-05",
        "date_precision": "day",
        "place": "Gulf of Finland",
        "title": "Cable damage in the Gulf of Finland",
    }
    unplaced = sea_too | {
        "event_id": "leiden:S3",
        "date": "2024-06-01",
        "date_precision": "year",
        "place": None,
        "geo_precision": None,
        "title": "Incident with no place in the source",
    }
    pd.concat([leiden, pd.DataFrame([sea_too, unplaced])]).to_csv(
        events_path("leiden"), index=False
    )


def test_the_incidents_page_lists_the_incidents_with_no_country_that_the_map_page_no_longer_shows(
    sample_data_dir,
):
    add_incidents_with_no_country()

    on_map = run_map()
    on_incidents = incidents_at(where="none")

    assert not [t for t in on_map.dataframe if "place" in t.value.columns]
    assert not [m for m in on_map.markdown if "no point on the map, no bar" in m.value]
    listed = incidents_table(on_incidents).value
    assert list(listed["date"]) == ["2025-03-05", "2024", "2022-01"]
    assert listed["place"].fillna("").tolist() == [
        "Gulf of Finland",
        "",
        "North Sea; Baltic Sea",
    ]
    assert on_incidents.segmented_control(key="where").format_func("none") == (
        "With no country"
    )


CONTEXT_TITLE = SOURCES[stanford.SOURCE].title
CONTEXT_CITATION = SOURCES[stanford.SOURCE].citation


def add_context_source(monkeypatch, tmp_path) -> None:
    """Serve two month files of the context source from the Hub.

    The oldest file starts on the 30th, not on the 1st, and the newest ends on
    the 3rd: From and To must come from the days in the files.
    """
    heatmap = (FIXTURES / "stanford_heatmap.json").read_bytes()
    files = {}
    for month, days in (("2026-10", (30, 31)), ("2026-11", (2, 3))):
        table = pd.concat(
            [
                stanford.reduce_day(
                    date(*map(int, month.split("-")), day), heatmap
                ).table
                for day in days
            ]
        )
        path = tmp_path / f"{month}.parquet"
        table.to_parquet(path, index=False)
        files[f"{stanford.TABLE}/{month}.parquet"] = path
    monkeypatch.setattr(
        hub,
        "fetch_month_ends",
        lambda commit, folder: files if folder == stanford.TABLE else {},
    )


def test_the_coverage_chart_has_no_bar_and_a_note_for_a_context_source_with_unreadable_files(
    sample_data_dir, monkeypatch, tmp_path
):
    broken = tmp_path / "2026-11.parquet"
    broken.write_text("not a parquet file", encoding="utf-8")
    monkeypatch.setattr(
        hub,
        "fetch_month_ends",
        lambda commit, folder: (
            {f"{stanford.TABLE}/2026-11.parquet": broken}
            if folder == stanford.TABLE
            else {}
        ),
    )

    at = open_page(run_app(), "data")

    (chart,) = at.get("plotly_chart")
    drawn = pio.from_json(chart.proto.spec).data[0]
    name = SOURCES[stanford.SOURCE].short_name
    assert name not in list(drawn.y)
    assert list(drawn.y) == [SOURCES[source].short_name for source in OPEN_SOURCES]
    assert f"No bar for {name}" in captions(at)


def sources_sent(at: AppTest) -> tuple[pa.Schema, str | None]:
    """The Arrow schema of the Sources section, and its missing-value text.

    The schema is as the app sends it to the browser. The text is what the
    browser draws for a missing value (None: the Streamlit default, "None").
    """
    proto = sources_table(at).proto
    schema = pa.ipc.open_stream(proto.arrow_data.data).schema
    return schema, proto.placeholder if proto.HasField("placeholder") else None


def test_the_sources_section_lists_a_context_source_with_a_blank_rows_cell(
    sample_data_dir, monkeypatch, tmp_path
):
    add_context_source(monkeypatch, tmp_path)
    at = run_app()

    table = sources_table(at).value.set_index("Source")
    schema, placeholder = sources_sent(at)
    assert list(table.index) == [
        SOURCES["eodi"].title,
        SOURCES["leiden"].title,
        CONTEXT_TITLE,
    ]
    assert pa.types.is_integer(schema.field("Rows").type)
    assert placeholder == ""
    assert table.loc[SOURCES["eodi"].title, "Rows"] == len(read_events("eodi"))
    assert pd.isna(table.loc[CONTEXT_TITLE, "Rows"])
    assert (
        table.loc[CONTEXT_TITLE, "From text"],
        table.loc[CONTEXT_TITLE, "To text"],
    ) == (
        "2026-10-30",
        "2026-11-03",
    )
    shown = json.loads(sources_table(at).proto.columns)
    assert (
        shown["From text"]["label"] == "From"
        and "approximate" in shown["To text"]["help"]
    )
    assert list(sources_table(at).value.columns).count("From text") == 1
    assert at.multiselect(key="sources").options == ["EODI", "Leiden"]
    assert at.multiselect(key="sources").value == ["eodi", "leiden"]
    columns = json.loads(sources_table(at).proto.columns)
    assert "no incidents" in columns["Rows"]["help"]
    assert "To column" in columns["Updated by source"]["help"]
    name = SOURCES[stanford.SOURCE].short_name
    assert f"{name} holds {stanford.Stanford.holds}" in captions(at)
    assert "no incidents" in captions(at)
    assert CONTEXT_CITATION in credits_page_text(at)
    assert link_columns(at) == {"link_eodi": "EODI", "link_leiden": "Leiden"}


def test_the_context_note_names_what_the_table_holds_in_the_language_of_the_session(
    sample_data_dir, marked_french_catalogue, language, monkeypatch, tmp_path
):
    add_context_source(monkeypatch, tmp_path)
    at = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    open_page(at, "data")

    name = SOURCES[stanford.SOURCE].short_name
    assert f"{name} holds [fr] {stanford.Stanford.holds}, no incidents" in captions(at)


def refuse(*args):
    raise ConnectionError("no network")


def test_a_context_source_whose_month_files_cannot_be_read_shows_blank_days(
    sample_data_dir, monkeypatch, tmp_path
):
    add_context_source(monkeypatch, tmp_path)
    monkeypatch.setattr(hub, "fetch_month_ends", refuse)
    at = run_app()

    table = sources_table(at).value.set_index("Source")
    assert list(table.index)[-2:] == [CONTEXT_TITLE, SOURCES["euvsdisinfo"].title]
    assert table.loc[CONTEXT_TITLE, ["Rows", "From text", "To text"]].isna().all()
    assert sources_sent(at)[1] == ""
    assert CONTEXT_CITATION in credits_page_text(at)


def test_a_context_source_with_no_month_file_on_the_hub_is_not_listed(
    sample_data_dir, monkeypatch, tmp_path
):
    add_context_source(monkeypatch, tmp_path)
    monkeypatch.setattr(hub, "fetch_month_ends", lambda commit, folder: {})
    at = run_app()

    assert CONTEXT_TITLE not in set(sources_table(at).value["Source"])
    assert CONTEXT_CITATION not in credits_page_text(at)


@pytest.fixture
def built_figures(monkeypatch):
    """Count of the figures built, by builder (the Plotly calls of the app)."""
    built = collections.Counter()

    def counted(function, label):
        def count(*args, **kwargs):
            built[label(kwargs)] += 1
            return function(*args, **kwargs)

        return count

    monkeypatch.setattr(px, "bar", counted(px.bar, lambda kwargs: "timeline"))
    monkeypatch.setattr(
        charts, "places", counted(charts.places, lambda kwargs: "points_map")
    )
    monkeypatch.setattr(
        charts,
        "domain_mix_chart",
        counted(charts.domain_mix_chart, lambda kwargs: "domain_mix"),
    )
    monkeypatch.setattr(
        go, "Choropleth", counted(go.Choropleth, lambda kwargs: "countries_map")
    )
    monkeypatch.setattr(
        go.Figure, "add_bar", counted(go.Figure.add_bar, lambda kwargs: "country_only")
    )
    return built


def test_a_second_session_with_the_same_filters_builds_no_figure(
    sample_data_dir, built_figures
):
    first = run_app()
    first_specs = [item.proto.spec for item in first.get("plotly_chart")]
    open_page(first, "map")
    first_specs += [item.proto.spec for item in first.get("plotly_chart")]
    assert set(built_figures) == {
        "timeline",
        "domain_mix",
        "points_map",
        "country_only",
        "countries_map",
    }
    built_figures.clear()
    second = run_app()
    second_specs = [item.proto.spec for item in second.get("plotly_chart")]
    open_page(second, "map")
    second_specs += [item.proto.spec for item in second.get("plotly_chart")]
    assert not built_figures
    assert second_specs == first_specs


def test_a_domain_change_builds_the_three_figures_again(sample_data_dir, built_figures):
    at = run_map()
    built_figures.clear()
    at.multiselect(key="domains").set_value(["espionage"]).run()
    assert "countries_map" in built_figures
    open_page(at, "overview")
    assert "timeline" in built_figures


def test_the_downloads_build_their_csv_only_when_the_reader_clicks(
    sample_data_dir, monkeypatch
):
    given = []
    built = []
    to_csv = pd.DataFrame.to_csv

    def count_to_csv(self, *args, **kwargs):
        built.append(1)
        return to_csv(self, *args, **kwargs)

    def record(label, data, file_name, **kwargs):
        given.append((file_name, data, kwargs))
        return False

    monkeypatch.setattr(
        st, "download_button", create_autospec(st.download_button, side_effect=record)
    )
    monkeypatch.setattr(pd.DataFrame, "to_csv", count_to_csv)
    open_page(run_app(), "events")
    assert not built
    assert [name for name, _, _ in given] == [CC_BY_FILE, CC_BY_NC_FILE]
    for _, data, kwargs in given:
        assert callable(data)
        assert kwargs["on_click"] == "ignore"
        assert len(read_csv(io.StringIO(data()))) > 0
    assert built == [1, 1]


def test_the_download_callable_keeps_the_selection_of_the_run_that_drew_it(
    sample_data_dir, downloads
):
    at = open_page(run_app(), "events")
    first_callable = downloads.latest(CC_BY_NC_FILE).data
    first_csv = first_callable()
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert not at.exception
    second_csv = downloads.latest(CC_BY_NC_FILE).data()
    assert second_csv != first_csv
    assert first_callable() == first_csv


@pytest.fixture
def table_runs(monkeypatch):
    """The number of times that the filtered tables are computed."""
    runs = []
    registry_tables = cache.registry_tables

    def counted(*args, **kwargs):
        runs.append(1)
        return registry_tables(*args, **kwargs)

    monkeypatch.setattr(cache, "registry_tables", counted)
    return runs


MAP_RUNS = ("where_split", "coordinate_coverage", "places")


def test_a_rerun_of_the_map_with_the_same_filters_computes_the_split_the_coverage_and_the_places_no_more(
    sample_data_dir, derived_runs
):
    def runs_of_the_map(runs):
        return {name: len(runs[name]) for name in MAP_RUNS}

    at = run_map()
    assert runs_of_the_map(derived_runs) == {
        "where_split": 1,
        "coordinate_coverage": 1,
        "places": 1,
    }
    at.run()
    assert runs_of_the_map(derived_runs) == {
        "where_split": 1,
        "coordinate_coverage": 1,
        "places": 1,
    }
    at.multiselect(key="domains").set_value(["air"]).run()
    assert runs_of_the_map(derived_runs) == {
        "where_split": 2,
        "coordinate_coverage": 2,
        "places": 2,
    }


def test_the_overview_a_rerun_of_it_and_the_map_with_the_same_filters_compute_the_split_once(
    sample_data_dir, derived_runs
):
    at = run_app()
    at.run()
    open_page(at, "map")
    assert len(derived_runs["where_split"]) == 1
    at.multiselect(key="domains").set_value(["espionage"]).run()
    assert len(derived_runs["where_split"]) == 2


def test_two_sessions_in_the_default_state_compute_the_tables_once(
    sample_data_dir, table_runs
):
    first = run_app()
    assert table_runs == [1]
    second = run_app()
    assert table_runs == [1]
    assert app_state(second) == app_state(first)


def test_a_new_day_or_revision_computes_the_tables_again(
    sample_data_dir, table_runs, monkeypatch
):
    run_app()
    monkeypatch.setattr(clock, "utc_today", lambda: utc_today() + pd.Timedelta(days=1))
    run_app()
    assert table_runs == [1, 1]
    fetch = hub.fetch
    monkeypatch.setattr(
        hub, "fetch", lambda revision: (fetch(revision)[0], "other" * 8, REVISION_DATE)
    )
    monkeypatch.setenv(hub.REVISION_VARIABLE, "v2.1.0")
    run_app()
    assert table_runs == [1, 1, 1]


def test_values_picked_in_another_order_share_the_tables_and_the_page(
    sample_data_dir, table_runs, downloads
):
    link_incidents()
    at = run_app()
    at.multiselect(key="countries").set_value(["SE", "BE"]).run()
    ordered = app_state(at, downloads)
    runs = len(table_runs)
    at.multiselect(key="countries").set_value(["BE", "SE"]).run()
    assert not at.exception
    assert len(table_runs) == runs
    assert app_state(at, downloads) == ordered


def test_a_session_does_not_change_the_tables_that_another_one_shares(
    sample_data_dir, downloads
):
    link_incidents()
    first = run_app()
    before = app_state(first, downloads)
    other = run_app()
    other.multiselect(key="sources").set_value(["leiden"]).run()
    first.multiselect(key="domains").set_value(["espionage"]).run()
    first.multiselect(key="domains").set_value(DOMAINS).run()
    assert app_state(first, downloads) == before


def bordered_notes(at: AppTest) -> list[str]:
    """The body text of the bordered blocks of the page."""
    return [
        md.value
        for block in bordered_blocks(at.main)
        for md in block.children.values()
        if md.type == "markdown"
    ]


@pytest.mark.parametrize(
    ("page", "sentence", "bordered"),
    [
        ("default_page", "Counts follow source coverage, not only reality", True),
        ("default_page", "A reported incident is not a confirmed one", False),
        ("map_page", "Incidents with a country and no point on the map", True),
        (
            "map_page",
            "An incident counts once in each country that one of its sources",
            True,
        ),
        ("map_page", "9 in a country only (bars)", False),
    ],
)
def test_a_chart_note_is_body_text_and_not_a_caption(request, page, sentence, bordered):
    at = request.getfixturevalue(page)
    assert any(sentence in note for note in body_notes(at))
    assert not any(sentence in caption.value for caption in at.caption)
    assert any(sentence in note for note in bordered_notes(at)) == bordered


@pytest.mark.parametrize(
    ("page", "rows"),
    [
        (
            "default_page",
            [
                [
                    "Incidents",
                    "Last 30 days",
                    "Countries affected",
                    "Officially attributed",
                ],
                ["At a place", "In a country only", "At sea only"],
            ],
        ),
        (
            "map_page",
            [["All incidents", "At a place", "In a country only", "At sea only"]],
        ),
    ],
    ids=["overview", "geography"],
)
def test_each_row_of_tiles_is_a_bordered_grid_with_one_cell_for_each_figure(
    request, page, rows
):
    at = request.getfixturevalue(page)
    grids = [grid for grid in at.grid if grid.get("metric")]
    assert len(grids) == len(rows)
    assert len(at.grid) == len(rows)
    for grid, labels in zip(grids, rows, strict=True):
        assert grid.column_count == 4
        assert grid.proto.wrap
        assert grid.border
        cells = list(grid.children.values())
        figures = []
        for cell in cells:
            (card,) = cell.children.values()
            flex = card.proto.flex_container
            assert not flex.border
            assert card.proto.height_config.use_stretch
            assert flex.justify == Block.FlexContainer.Justify.SPACE_BETWEEN
            kinds = [child.type for child in card_children(cell)]
            assert kinds[0] == "metric"
            assert set(kinds[1:]) <= {"page_link"}
            assert len(kinds) <= 2
            figures.append(card_children(cell)[0])
        assert [figure.label for figure in figures] == labels
        assert all(figure.help for figure in figures)
        assert not any(figure.proto.show_border for figure in figures)


def test_a_place_tile_has_the_same_help_on_the_overview_and_the_geography_page(
    default_page, map_page
):
    def helps(at):
        return {metric.label: metric.help for metric in at.metric}

    overview, geography = helps(default_page), helps(map_page)
    place = ["At a place", "In a country only", "At sea only"]
    assert [overview[label] for label in place] == [geography[label] for label in place]
    assert geography["All incidents"] == overview["Incidents"]
    assert "only a sea and no country" in overview["At sea only"]


def card_children(cell) -> list:
    """The elements of a tile of a tile row: the children of its one container.

    The figure and the captions under it sit in one inner container; its
    elements come in the place of the container, and the captions are left out:
    a test of a caption reads the captions of the tile or of the page.
    """
    (card,) = cell.children.values()
    return [
        inner
        for child in card.children.values()
        for inner in (
            child.children.values() if child.type == "flex_container" else [child]
        )
        if inner.type != "caption"
    ]


def ancestors_of(at: AppTest, kind: str) -> list[list[str]]:
    """For each element of this type, the kinds of its parents, outermost first.

    A parent is `border` for a bordered block, `expander` for an expander, and
    `block` for any other container.
    """
    found: list[list[str]] = []

    def walk(block, parents):
        for child in block.children.values():
            if child.type == kind:
                found.append(parents)
            if hasattr(child, "children"):
                if child.type == "expander":
                    walk(child, [*parents, "expander"])
                elif (
                    child.type == "flex_container" and child.proto.flex_container.border
                ):
                    walk(child, [*parents, "border"])
                else:
                    walk(child, [*parents, "block"])

    walk(at.main, [])
    return found


@pytest.mark.parametrize(
    ("path", "charts", "tables_expected", "frame"),
    [
        ("overview", 2, 3, "border"),
        ("map", 3, 0, "border"),
        ("countries", 2, 2, "border"),
        ("actors", 3, 1, "expander"),
        ("data", 1, 2, "border"),
    ],
)
def test_each_chart_sits_in_a_card_and_no_table_does(
    sample_data_dir, path, charts, tables_expected, frame
):
    at = open_page(run_app(), path)
    assert not at.exception
    assert not any(bordered_blocks(card) for card in bordered_blocks(at.main))
    drawn = ancestors_of(at, "plotly_chart")
    assert len(drawn) >= charts
    assert all(frame in parents for parents in drawn)
    tables = ancestors_of(at, "dataframe")
    assert len(tables) >= tables_expected
    assert not any("border" in parents for parents in tables)


@pytest.mark.parametrize(
    ("page", "charts"), [("default_page", 2), ("map_page", 3)], ids=["overview", "map"]
)
def test_every_chart_turns_scroll_zoom_off(request, page, charts):
    configs = [
        json.loads(item.proto.config)
        for item in request.getfixturevalue(page).get("plotly_chart")
    ]
    assert len(configs) == charts
    assert all(config["scrollZoom"] is False for config in configs)


def stop_marks(fig) -> list[tuple[str, pd.Timestamp]]:
    """The label and the date of each line that marks a source stop."""
    lines = [pd.Timestamp(shape.x0) for shape in fig.layout.shapes]
    labels = [note.text for note in fig.layout.annotations]
    assert [pd.Timestamp(note.x) for note in fig.layout.annotations] == lines
    return list(zip(labels, lines, strict=True))


def set_today(monkeypatch, day: str) -> None:
    now = pd.Timestamp(day, tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


def leiden_stop_mark(at: AppTest) -> pd.Timestamp:
    """The date of the Leiden stop line, with no bar of the timeline under it."""
    fig = chart(at, 0)
    label, mark = stop_marks(fig)[0]
    assert "Leiden" in label
    under_the_line = [
        x
        for trace in fig.data
        for x in trace.x
        if abs(pd.Timestamp(x) - mark) < pd.Timedelta(milliseconds=trace.width) / 2
    ]
    assert not under_the_line
    return mark


@pytest.mark.parametrize(
    ("today", "period", "countries", "expected"),
    [
        ("2026-12-02", "all", ["Bulgaria"], "2023-08-16 12:00"),
        ("2023-09-20", "90d", [], "2023-08-31 12:00"),
    ],
    ids=["monthly-bins", "weekly-bins"],
)
def test_the_timeline_marks_the_gap_after_the_bin_of_the_last_day(
    sample_data_dir, monkeypatch, today, period, countries, expected
):
    set_today(monkeypatch, today)
    at = run_app()
    at.selectbox(key="period").set_value(period).run()
    at.multiselect(key="countries").set_value(countries).run()
    assert leiden_stop_mark(at) == pd.Timestamp(expected)


def test_the_marks_change_no_bar(sample_data_dir, monkeypatch):
    marked = chart(run_app(), 0)
    assert stop_marks(marked)
    monkeypatch.setitem(
        SOURCES, "leiden", dataclasses.replace(SOURCES["leiden"], gap_reason="")
    )
    st.cache_resource.clear()
    plain = chart(run_app(), 0)
    assert not stop_marks(plain)
    assert bar_heights(marked) == bar_heights(plain)


def test_the_note_names_the_stop_of_a_frozen_source_also_when_it_is_off_the_chart(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    at = run_app()
    at.selectbox(key="period").set_value("12m").run()
    assert not stop_marks(chart(at, 0))
    (note,) = [text for text in body_notes(at) if "covers events up to" in text]
    assert f"{LEIDEN_SHOWN} covers events up to August 2023." in note
    assert SOURCES["leiden"].gap_reason in note


def test_the_note_names_the_stop_when_no_event_is_left_in_the_period(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    at = run_app()
    at.multiselect(key="sources").set_value(["leiden"])
    at.selectbox(key="period").set_value("12m").run()
    assert not at.exception
    assert at.info[0].value == "No incident matches these filters."
    assert drawn_after_the_message(at) == ["markdown"]
    assert not at.get("plotly_chart")
    assert not at.expander
    (note,) = [text for text in body_notes(at) if "covers events up to" in text]
    assert note.startswith(f"{LEIDEN_SHOWN} covers events up to ")
    assert SOURCES["leiden"].gap_reason in note
    assert note in bordered_notes(at)


def add_year_dated_incident():
    """Add a located EODI incident that the source dates to 2024 only."""
    eodi = read_events("eodi")
    year = eodi.iloc[0].to_dict() | {
        "event_id": "eodi:YEAR",
        "date": "2024-01-01",
        "date_precision": "year",
        "lat": 50.0,
        "lon": 8.0,
        "geo_precision": "exact",
    }
    pd.concat([eodi, pd.DataFrame([year])]).to_csv(events_path("eodi"), index=False)


def bar_heights(fig) -> list[tuple[str, pd.Timestamp, int]]:
    return sorted(
        (trace.name, pd.Timestamp(x), n)
        for trace in fig.data
        for x, n in zip(trace.x, decoded(trace.y), strict=True)
    )


def marker_count(at: AppTest) -> int:
    return sum(
        len(decoded(trace.lat)) for trace in chart(at, 0).data if trace.lat is not None
    )


def year_dated_reading(at: AppTest) -> dict:
    """What the year-dated incident changes: the count, the bars, the note, the markers."""
    reading = {
        "incidents": incident_count(at),
        "bars": bar_heights(chart(at, 0)),
        "notes": [text for text in body_notes(at) if "left out of the bars" in text],
    }
    open_page(at, "map")
    return reading | {"markers": marker_count(at)}


def test_a_year_dated_incident_counts_and_shows_on_the_map_but_in_no_bar(
    sample_data_dir,
):
    before = year_dated_reading(run_app())
    add_year_dated_incident()
    st.cache_resource.clear()
    after = year_dated_reading(run_app())

    assert after["incidents"] == before["incidents"] + 1
    assert after["markers"] == before["markers"] + 1
    assert after["bars"] == before["bars"]
    (note,) = after["notes"]
    assert "1 incident" in note
    assert not before["notes"]


BLOCKS_UNDER_OVERVIEW_CHARTS = [
    "How to read the counts",
    "Where each source stops",
]
BLOCKS_UNDER_THE_MAP = ["Markers and legend", "Sources with and without coordinates"]


def blocks(at: AppTest) -> dict[str, list[str]]:
    return {block.label: [md.value for md in block.markdown] for block in at.expander}


def test_the_chart_details_sit_in_blocks_closed_on_load(sample_data_dir, monkeypatch):
    set_today(monkeypatch, "2026-12-02")
    at = run_app()
    details = [b for b in at.expander if not b.label.endswith(", as a table")]
    assert [block.label for block in details] == BLOCKS_UNDER_OVERVIEW_CHARTS
    assert not any(block.proto.expanded for block in at.expander)
    assert all(block.proto.type == Block.Expandable.COMPACT for block in details)
    tables = [b for b in at.expander if b.label.endswith(", as a table")]
    assert len(tables) == 2
    assert all(b.proto.type == Block.Expandable.DEFAULT for b in tables)
    bordered = " ".join(bordered_notes(at))
    assert "Counts follow source coverage" in bordered
    assert not any(
        "Counts follow source coverage" in text
        for texts in blocks(at).values()
        for text in texts
    )
    open_page(at, "map")
    assert [block.label for block in at.expander] == BLOCKS_UNDER_THE_MAP
    assert not any(block.proto.expanded for block in at.expander)
    assert all(block.proto.type == Block.Expandable.COMPACT for block in at.expander)
    details = blocks(at)
    markers = " ".join(details["Markers and legend"])
    assert "choose the place in the list under the map" in markers
    assert "It is not the Domain filter" in markers
    where = " ".join(details["Sources with and without coordinates"])
    assert f"Sources with coordinates: {EODI_SHOWN}." in where
    assert f"Sources with no coordinates: {LEIDEN_SHOWN}." in where


def test_the_measured_counts_block_keeps_the_default_type(sample_data_dir):
    at = open_page(run_app(), "data")
    block = next(b for b in at.expander if b.label.startswith("Measured counts"))
    assert block.proto.type == Block.Expandable.DEFAULT


def test_a_selection_with_no_stopped_source_has_no_stop_block(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    at = run_app()
    at.multiselect(key="sources").set_value(["eodi"]).run()
    assert not at.exception
    assert "Where each source stops" not in [block.label for block in at.expander]
    bordered = " ".join(bordered_notes(at))
    assert "Counts follow source coverage" in bordered
    assert "does not mean fewer incidents" not in bordered


def test_the_map_blocks_do_not_show_when_no_selected_incident_has_coordinates(
    sample_data_dir,
):
    at = run_map()
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert not at.exception
    assert not at.expander


def test_the_view_state_follows_the_filters_and_returns_to_its_start_after_an_undo(
    sample_data_dir,
):
    at = run_app()
    start = copy.deepcopy(at.session_state["view"])
    at.multiselect(key="countries").set_value(["BE", "AT"]).run()
    assert at.session_state["view"] == dataclasses.replace(
        start,
        filters=dataclasses.replace(start.filters, countries=("AT", "BE")),
        countries=["BE", "AT"],
        query="countries=BE&countries=AT",
        values={**start.values, "countries": ["BE", "AT"]},
        unfiltered=False,
    )
    at.multiselect(key="countries").set_value([]).run()
    assert at.session_state["view"] == start


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        pytest.param({"period": "all", "sources": ["a", "b"]}, "", id="all-default"),
        pytest.param(
            {"period": "90d", "sources": ["b", "a"]}, "period=90d", id="period-only"
        ),
        pytest.param(
            {"period": "all", "sources": ["a"]}, "sources=a", id="narrowed-list"
        ),
        pytest.param(
            {"period": "all", "sources": []}, "sources=", id="emptied-list-clears"
        ),
    ],
)
def test_the_share_query_holds_only_the_filters_that_are_not_at_their_default(
    values, expected
):
    defaults = {"period": "all", "sources": ["a", "b"]}
    assert filter_query.share_query(values, defaults) == expected


def test_the_view_query_reads_the_default_categories_of_the_chosen_domains():
    values = {
        "period": "all",
        "sources": ["a", "b"],
        "domains": ["air"],
        "categories": filter_query.categories_of(["air"]),
        "actors": [],
        "attributions": ATTRIBUTIONS,
        "statuses": DEFAULT_STATUSES,
        "countries": [],
    }

    assert filter_query.view_query(values, ["b", "a"]) == "domains=air"


@pytest.mark.parametrize(
    ("given", "default", "expected"),
    [
        pytest.param(None, ["a", "b"], ["a", "b"], id="absent-keeps-default"),
        pytest.param(["b", "x"], ["a", "b"], ["b"], id="invalid-value-dropped"),
        pytest.param(["x"], ["a", "b"], ["a", "b"], id="no-valid-value-keeps-default"),
        pytest.param([""], ["a", "b"], [], id="empty-parameter-empties-the-list"),
        pytest.param(["b", "b"], ["a", "b"], ["b"], id="repeated-value-counts-once"),
        pytest.param(["x", "b", "a"], "a", "b", id="scalar-takes-first-valid"),
        pytest.param(["x"], "a", "a", id="scalar-with-no-valid-value-keeps-default"),
    ],
)
def test_a_link_value_keeps_the_options_once_and_falls_back_to_the_default(
    given, default, expected
):
    assert sidebar.link_value(given, ["a", "b"], default) == expected


THREE_FILTERS = {"sources": ["leiden"], "statuses": ["confirmed"], "countries": ["BE"]}


def test_a_link_with_three_filters_shows_the_figures_of_the_same_filters_set_by_hand(
    sample_data_dir, downloads
):
    link_incidents()
    by_hand = run_app()
    default = app_state(by_hand, downloads)
    for key, value in THREE_FILTERS.items():
        by_hand.multiselect(key=key).set_value(value).run()
    expected = app_state(by_hand, downloads)
    assert expected["figures"] != default["figures"]

    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params.update(THREE_FILTERS)
    at.run()
    assert not at.exception
    for key, value in THREE_FILTERS.items():
        assert at.multiselect(key=key).value == value
    assert app_state(at, downloads) == expected
    assert at.query_params == {
        "sources": "leiden",
        "statuses": "confirmed",
        "countries": "BE",
        "where": "all",
    }


def test_the_overview_page_shows_no_box_with_the_address(sample_data_dir):
    at = run_app()
    assert not at.exception
    assert len(at.code) == 0
    assert "Link to this view" not in [caption.value for caption in at.caption]


def test_the_address_follows_the_filters_and_loses_a_filter_set_back_to_its_default(
    sample_data_dir, downloads
):
    link_incidents()
    at = run_app()
    assert at.query_params == {}
    at.selectbox(key="period").set_value("90d").run()
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert at.query_params == {"period": "90d", "sources": "leiden"}
    at.selectbox(key="period").set_value("all").run()
    assert at.query_params == {"sources": "leiden"}


def test_the_address_keeps_the_parameters_that_the_filters_do_not_own(
    sample_data_dir, downloads
):
    link_incidents()
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params.update({"lang": "fr", "sources": "leiden", "utm_source": "x"})
    at.run()
    assert at.query_params == {"lang": "fr", "sources": "leiden", "utm_source": "x"}
    at.multiselect(key="sources").set_value(["eodi", "leiden"]).run()
    assert at.query_params == {"lang": "fr", "utm_source": "x"}


@pytest.mark.parametrize(
    ("from_address", "from_session", "locale", "expected"),
    [
        (["fr"], "en", "en-US", "fr"),
        ([], "fr", "en-US", "fr"),
        ([], None, "fr-CA", "fr"),
        ([], None, "FR_ca", "fr"),
        ([], None, "de-DE", "en"),
        ([], None, None, "en"),
        (["de"], "fr", None, "fr"),
        ([""], None, "fr", "fr"),
        (["';alert(1)//"], None, None, "en"),
        (["x", "fr", "en"], None, None, "fr"),
    ],
    ids=[
        "address-first",
        "session-second",
        "locale-region-third",
        "locale-underscore-capitals",
        "other-locale",
        "no-locale",
        "other-code-ignored",
        "empty-ignored",
        "quote-ignored",
        "first-valid-of-a-repeated-key",
    ],
)
def test_the_language_order_is_address_session_locale_then_english(
    from_address, from_session, locale, expected
):
    both = ["en", "fr"]
    assert (
        language.choose_language(from_address, from_session, locale, both) == expected
    )


@pytest.mark.parametrize(
    ("from_address", "from_session", "locale"),
    [(["fr"], None, None), ([], "fr", None), ([], None, "fr")],
    ids=["address", "session", "browser"],
)
def test_a_language_that_is_not_offered_is_skipped_from_each_source(
    from_address, from_session, locale
):
    assert language.choose_language(from_address, from_session, locale, ["en"]) == "en"


def test_the_page_offers_french_only_with_a_compiled_french_catalogue(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    assert language.offered() == ["en"]
    catalogue = tmp_path / "fr" / "LC_MESSAGES"
    catalogue.mkdir(parents=True)
    (catalogue / "messages.po").write_text("")
    assert language.offered() == ["en"]
    (catalogue / "messages.mo").write_bytes(b"")
    assert language.offered() == ["en", "fr"]


def test_the_script_of_the_page_language_is_written_for_en_and_fr_only():
    assert language.language_script("fr") == (
        "<script>document.documentElement.lang='fr'</script>"
    )
    assert language.language_script("';alert(1)//") is None


def test_the_switch_changes_the_language_and_the_address_and_the_link_keeps_it(
    sample_data_dir, labels_catalogue, language
):
    at = run_app()
    assert at.query_params == {}
    at.get("segmented_control")[0].set_value("fr").run()
    assert at.query_params == {"lang": "fr"}
    assert at.session_state["view"].language == "fr"
    i18n.set_language_provider(lambda: "fr")
    at.selectbox(key="period").set_value("90d").run()
    assert at.selectbox(key="period").value == "90d"
    assert at.query_params == {"lang": "fr", "period": "90d"}


def test_a_link_with_lang_opens_the_page_in_that_language_and_the_link_keeps_it(
    sample_data_dir, labels_catalogue
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params["lang"] = "fr"
    at.run()
    assert not at.exception
    assert at.session_state["view"].language == "fr"
    assert at.query_params == {"lang": "fr"}
    assert "lang='fr'" in "".join(html.proto.body for html in at.get("html"))


def test_with_no_french_catalogue_the_page_has_no_switch_and_opens_in_english(
    sample_data_dir, tmp_path, monkeypatch
):
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    at = run_app("fr")
    assert len(at.segmented_control) == 0
    assert at.session_state["view"].language == "en"
    scripts = "".join(html.proto.body for html in at.get("html"))
    assert "lang='en'" in scripts
    assert "lang='fr'" not in scripts


def test_the_switch_offers_english_and_french_with_a_french_catalogue(
    sample_data_dir, labels_catalogue
):
    at = run_app()
    assert at.segmented_control(key="language").options == ["English", "Français"]


def test_choosing_french_in_the_switch_shows_a_french_page_and_puts_lang_in_the_address(
    sample_data_dir, real_french_catalogue, language
):
    at = run_app()
    assert at.query_params == {}
    at.get("segmented_control")[0].set_value("fr").run()
    assert at.query_params == {"lang": "fr"}
    i18n.set_language_provider(lambda: "fr")
    at._page_hash = calc_hash("map")
    at.run()

    assert not at.exception
    assert at.query_params["lang"] == "fr"
    assert "Géographie" in [title.value for title in at.title]


def test_a_session_with_no_lang_and_a_french_locale_opens_in_french(
    sample_data_dir, real_french_catalogue, language
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.context["locale"] = "fr-FR"
    at.run()
    assert not at.exception

    assert at.session_state["view"].language == "fr"
    assert "Voir sur la carte (Géographie)" in page_texts(at)


def chart_and_option_texts(at: AppTest) -> list[str]:
    """The options of each widget, and the title, axis titles and legend names of each chart."""
    found = []
    for kind in ("selectbox", "multiselect", "radio", "segmented_control"):
        for widget in at.get(kind):
            found += [str(option) for option in widget.options]
    for index in range(len(at.get("plotly_chart"))):
        fig = chart(at, index)
        found.append(fig.layout.title.text)
        for name, axis in fig.layout.to_plotly_json().items():
            if name.startswith(("xaxis", "yaxis")):
                found.append(axis.get("title", {}).get("text"))
        found += [trace.name for trace in fig.data if trace.showlegend is not False]
    return [text for text in found if text]


def message_pattern(text: str) -> re.Pattern:
    """A pattern that a text of this message matches: a field `%(name)s` matches any text."""
    parts = check.PLACEHOLDER.split(text)[::2]
    return re.compile(".+?".join(map(re.escape, parts)), re.DOTALL)


def english_and_french_patterns() -> tuple[list[re.Pattern], list[re.Pattern]]:
    """The patterns of the English texts that the French catalogue words differently, and of the French.

    A text of the page that matches an English pattern and no French one is an
    English text of the app.
    """
    with (REAL_LOCALES / "fr" / "LC_MESSAGES" / "messages.po").open("rb") as file:
        catalog = read_po(file)
    english, french = [], []
    for message in catalog:
        if not message.id:
            continue
        ids = message.id if isinstance(message.id, tuple) else (message.id,)
        strings = (
            message.string if isinstance(message.string, tuple) else (message.string,)
        )
        french += [
            message_pattern(text) for text in strings if text and text not in ids
        ]
        english += [message_pattern(text) for text in ids if text not in strings]
    return english, french


def test_the_french_geography_page_translates_the_two_counts_of_a_country(
    sample_data_dir, real_french_catalogue
):
    at = run_map("fr")

    table = bars_table(at)
    hover = chart(at, -1).data[1].hovertext[0]
    assert {ALL_INCIDENTS_COLUMN, NO_POINT_COLUMN}.isdisjoint(table.columns)
    assert "with no point on the map" not in hover
    assert "The bars count only the incidents with no point" not in captions(at)


@pytest.mark.parametrize("url_path", PAGE_PATHS)
def test_every_page_shows_no_english_text_of_the_app_with_the_real_french_catalogue(
    sample_data_dir, real_french_catalogue, language, url_path
):
    at = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    at = open_page(at, url_path)
    i18n.set_language_provider(lambda: "en")

    english, french = english_and_french_patterns()
    texts = page_texts(at) + chart_and_option_texts(at)
    assert texts
    assert [
        text
        for text in texts
        if any(p.fullmatch(text) for p in english)
        and not any(p.fullmatch(text) for p in french)
    ] == []


def countries_map_bar_title(at: AppTest) -> str:
    for index in range(len(at.get("plotly_chart"))):
        fig = chart(at, index)
        if fig.data and fig.data[0].type == "choropleth":
            return fig.data[-1].colorbar.title.text
    raise AssertionError("the page has no countries map")


def test_two_sessions_in_two_languages_each_read_the_labels_and_figures_in_their_own(
    sample_data_dir, labels_catalogue
):
    french = run_map("fr")
    english = run_map("en")
    for at, lang, domain, axis in [
        (french, "fr", "Aerien", "Signalements"),
        (english, "en", "Air", "Incidents"),
    ]:
        assert domain in at.multiselect(key="domains").options
        assert countries_map_bar_title(at) == axis
        i18n.set_language_provider(lambda lang=lang: lang)
        assert domain in set(incident_table(at)["domain_label"])
    assert "Aerien" not in english.multiselect(key="domains").options


def test_the_hub_is_read_once_for_two_languages_that_each_keep_their_labels(
    sample_data_dir, labels_catalogue, hub_fetches
):
    run_map("fr")
    run_map("en")

    assert hub_fetches == [hub.configured_revision()]
    french = cache.prepared_events(None, REVISION, "fr")
    english = cache.prepared_events(None, REVISION, "en")
    assert french is not english
    assert "Aerien" in set(french["domain_label"])
    assert "Aerien" not in set(english["domain_label"])


def test_the_hub_read_runs_in_a_thread_with_no_session_and_no_language(
    sample_data_dir, monkeypatch
):
    def no_session() -> str:
        raise AssertionError("the read asked for the language of a session")

    monkeypatch.setattr(i18n, "_provider", no_session)
    monkeypatch.setattr(cache, "session_language", no_session)
    result = []
    thread = threading.Thread(
        target=lambda: result.append(cache.read_hub.__wrapped__(REVISION))
    )
    thread.start()
    thread.join()

    (published,) = result
    assert published.revision == REVISION
    assert len(published.events) == len(read_all_events())


def test_the_sessions_and_the_preparation_leave_the_events_of_the_read_unchanged(
    sample_data_dir, labels_catalogue
):
    published = cache.read_hub(hub.configured_revision())
    before = published.events.copy(deep=True)

    run_map("fr")
    run_map("en")

    assert cache.read_hub(hub.configured_revision()) is published
    pd.testing.assert_frame_equal(published.events, before)
    assert not pd.api.types.is_datetime64_any_dtype(published.events["date"])


def test_another_commit_of_the_same_revision_shows_its_incidents_tables_and_footer(
    sample_data_dir, monkeypatch
):
    before = run_app()
    kept = read_all_events().iloc[:-3]
    path = sample_data_dir / "other.parquet"
    kept.to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, "d" * 40, "2026-12-01"))
    cache.read_hub.clear()

    after = run_app()

    shown = kept[kept["event_status"] != "dismissed"]
    assert incident_count(after) == len(shown) < incident_count(before)
    assert f"revision {'d' * 7} of 2026-12-01" in after.caption[-1].value
    assert f"revision {REVISION[:7]}" in before.caption[-1].value


def hub_down(monkeypatch, error):
    def refuse(revision):
        raise error

    monkeypatch.setattr(hub, "fetch", refuse)
    cache.read_hub.clear()


@pytest.fixture
def snapshot_folder(tmp_path, monkeypatch):
    """A snapshot of the first rows only, so that it differs from the Hub read."""
    folder = tmp_path / "snapshot"
    folder.mkdir()
    read_all_events().iloc[:3].to_parquet(folder / "events.parquet")
    monkeypatch.setenv(hub.SNAPSHOT_VARIABLE, str(folder))


@pytest.mark.parametrize(
    ("error", "notice"),
    [
        pytest.param(
            ConnectionError("no network"),
            "The Hub could not be reached",
            id="unreachable",
        ),
        pytest.param(
            KeyError("Invalid rev id"),
            f"The data could not be read at revision {hub.DEFAULT_REVISION}",
            id="unreadable",
        ),
    ],
)
def test_a_failed_read_after_a_good_one_keeps_its_data_and_the_next_good_read_replaces_them(
    sample_data_dir, snapshot_folder, monkeypatch, table_runs, error, notice
):
    runs = []
    prepare = cache.prepare_events
    monkeypatch.setattr(
        cache, "prepare_events", lambda events: runs.append(1) or prepare(events)
    )
    quality = pd.DataFrame(
        [("2026-11-26T03:00:00+00:00", "eodi", "2026-11-26T02:00:00+00:00")],
        columns=["run_at", "source", "last_fetch_at"],
    )
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)
    cache.read_hub.clear()
    good = run_app()
    done = (len(runs), len(table_runs))

    hub_down(monkeypatch, error)
    failed = run_app()

    assert incident_count(failed) == incident_count(good)
    assert (len(runs), len(table_runs)) == done
    footer = failed.markdown[-1].value
    assert notice in footer
    assert "last successful read (revision" in footer
    assert f"revision {REVISION[:7]} of {REVISION_DATE}" in footer
    assert "snapshot" not in footer

    kept = read_all_events().iloc[:-3]
    path = sample_data_dir / "newer.parquet"
    kept.to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, "e" * 40, "2026-12-02"))
    cache.read_hub.clear()
    after = run_app()

    assert incident_count(after) == len(kept[kept["event_status"] != "dismissed"])
    assert f"revision {'e' * 7} of 2026-12-02" in after.caption[-1].value
    assert "Data: " in after.caption[-1].value
    held = cache.last_good_read().of(hub.configured_revision())
    assert held.revision == "e" * 40


def test_a_second_failed_read_keeps_the_same_data_with_its_own_cause_and_the_good_read_stays_held(
    sample_data_dir, snapshot_folder, monkeypatch
):
    revision = hub.configured_revision()
    good = cache.read_hub(revision)
    hub_down(monkeypatch, ConnectionError("no network"))
    first = cache.read_hub(revision)
    hub_down(monkeypatch, KeyError("Invalid rev id"))
    second = cache.read_hub(revision)

    assert (first.failure, second.failure) == (hub.UNREACHABLE, hub.UNREADABLE)
    assert first.events is second.events is good.events
    assert cache.last_good_read().of(revision) is good


def test_a_failed_read_of_another_revision_gives_the_snapshot_not_the_last_good_read(
    sample_data_dir, snapshot_folder, monkeypatch
):
    good = cache.read_hub(hub.configured_revision())
    hub_down(monkeypatch, ConnectionError("no network"))

    other = cache.read_hub("other")

    assert other.from_snapshot
    assert len(other.events) == 3 != len(good.events)
    assert cache.last_good_read().of(hub.DEFAULT_REVISION) is good


def test_a_later_read_of_the_same_commit_shows_the_quality_table_that_the_first_lacked(
    sample_data_dir, monkeypatch
):
    blank = "Refresh time unknown (no quality table)"
    assert blank in captions(run_app())
    runs = [("2026-11-26T03:00:00+00:00", "eodi", "2026-11-26T02:00:00+00:00")]
    quality = pd.DataFrame(runs, columns=["run_at", "source", "last_fetch_at"])
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)
    cache.read_hub.clear()

    assert "Last refreshed 2026-11-26 02:00 UTC" in captions(run_app())


def test_a_cached_body_builds_its_text_in_the_language_of_its_argument_with_no_session(
    sample_data_dir, labels_catalogue, language
):
    language("en")
    raw = cache.read_hub(hub.configured_revision()).events

    events = cache.prepared_events(raw, REVISION, "fr")
    timeline = pd.DataFrame(
        {"line_date": pd.to_datetime(["2025-01-06"]), "value": ["Air"]}
    )
    figure = cache.timeline_chart(
        timeline, config_theme(False), True, (), REVISION_DATE, "", "fr"
    )

    assert "Aerien" in set(events["domain_label"])
    assert figure.layout.yaxis.title.text == "Signalements"
    assert i18n.gettext("Incidents") == "Incidents"


def test_a_key_in_another_language_than_the_session_holds_the_text_of_its_key(
    sample_data_dir, labels_catalogue, language
):
    language("en")
    loaded = cache.load_in("fr")
    key = cache.state_key(loaded, default_filters(loaded.published))
    tables = cache.tables_at(loaded, key)

    assert key.language == "fr"
    assert "Aerien" in set(tables.shown.rows["domain_label"])


def test_two_sessions_in_two_languages_each_list_the_incidents_of_a_place_in_their_own(
    sample_data_dir, labels_catalogue, language
):
    share_places(3)
    french = run_map("fr")
    i18n.set_language_provider(lambda: "fr")
    place_selector(french).select_index(0).run()
    english = run_map("en")
    i18n.set_language_provider(lambda: "en")
    place_selector(english).select_index(0).run()

    french_labels = table_with(french, "chosen place", {"status_label"}).value
    english_labels = table_with(english, "chosen place", {"status_label"}).value
    assert "Aerien" in set(french_labels["domain_label"])
    assert "Aerien" not in set(english_labels["domain_label"])


def add_incidents_for_the_notes():
    """Add to EODI an incident dated to 2026 only and one in the United States."""
    eodi = read_events("eodi")
    year = eodi.iloc[0].to_dict() | {
        "event_id": "eodi:YEAR",
        "date": "2026-01-01",
        "date_precision": "year",
        "countries": "DE",
    }
    outside = eodi.iloc[0].to_dict() | {
        "event_id": "eodi:US",
        "date": "2026-03-01",
        "countries": "US",
    }
    rows = pd.DataFrame([year, outside])
    pd.concat([eodi, rows]).to_csv(events_path("eodi"), index=False)


def notes_of(at: AppTest) -> dict[str, str]:
    (left_out,) = [text for text in block_texts(at) if "left out of the bars" in text]
    (month,) = month_notes(at)
    return {"left_out": left_out, "month": month, "countries": countries_help(at)}


def block_texts(at: AppTest) -> list[str]:
    return [md.value for block in at.expander for md in block.markdown]


def test_two_sessions_in_two_languages_each_read_the_notes_and_the_help_in_their_own(
    sample_data_dir, marked_french_catalogue, language, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    add_incidents_for_the_notes()
    sessions = {}
    for lang in ["fr", "en"]:
        at = run_app(lang)
        # AppTest sends each multiselect value as its shown text, made by the
        # format function after the run: the provider must give the language of
        # this session then, or the values do not match the options and drop.
        i18n.set_language_provider(lambda lang=lang: lang)
        at.selectbox(key="period").set_value(LAST_YEAR)
        at.multiselect(key="sources").set_value(EVERY_SOURCE).run()
        assert not at.exception
        assert at.selectbox(key="period").value == LAST_YEAR
        assert at.multiselect(key="sources").value == EVERY_SOURCE
        assert at.multiselect(key="domains").value == DOMAINS
        sessions[lang] = notes_of(at)

    french, english = sessions["fr"], sessions["en"]
    assert french["left_out"].startswith("[fr] 1 incident is left out of the bars")
    assert french["month"].startswith("[fr] Some dates are known")
    assert french["countries"].startswith("[fr] States of the European list")
    assert "[fr] The incidents also name states outside the list" in french["countries"]
    assert english["left_out"].startswith("1 incident is left out of the bars")
    assert english["month"].startswith("Some dates are known")
    assert english["countries"].startswith("States of the European list")
    assert "The incidents also name states outside the list" in english["countries"]
    assert not any("[fr]" in text for text in english.values())


CHOSEN_SOURCES = ["leiden", "cedb"]
TEXT_ELEMENTS = {"title", "header", "subheader", "markdown", "caption", "info"}


def page_texts(at: AppTest) -> list[str]:
    """Each text that the page shows, from the sidebar and the main block.

    Titles, notes, labels, helps, placeholders and the labels, helps and link
    texts of the table columns. A link column named after a source is data.
    """
    found = []

    def walk(block):
        for child in block.children.values():
            if child.type in TEXT_ELEMENTS:
                found.append(child.value)
            for attribute in ("label", "help", "placeholder"):
                text = getattr(child, attribute, None)
                if isinstance(text, str) and text:
                    found.append(text)
            if child.type == "dataframe":
                for name, column in json.loads(child.proto.columns).items():
                    if not name.startswith("link_"):
                        found.append(column.get("label", ""))
                    found.append(column.get("help", ""))
                    found.append(column.get("type_config", {}).get("display_text", ""))
            if hasattr(child, "children"):
                walk(child)

    walk(at.main)
    walk(at.sidebar)
    return [text for text in found if text]


def test_two_sessions_in_two_languages_each_show_their_own_page_texts(
    sample_data_dir, marked_french_catalogue, language, monkeypatch, tmp_path
):
    set_today(monkeypatch, "2026-12-02")
    publish_with_cedb(monkeypatch, tmp_path)
    assert (
        "[[fr] © OpenStreetMap contributors](https://www.openstreetmap.org/copyright)"
        in captions(run_map("fr"))
    )
    french = run_app("fr")
    # The provider answers French while the values of the multiselect are read:
    # see the test of the notes above.
    i18n.set_language_provider(lambda: "fr")
    french.multiselect(key="sources").set_value(CHOSEN_SOURCES).run()
    assert not french.exception
    assert french.multiselect(key="sources").value == CHOSEN_SOURCES
    english = run_app("en")
    i18n.set_language_provider(lambda: "en")

    assert [
        text for text in page_texts(french) if "[fr]" not in text and text != SITE_NAME
    ] == []
    assert not any("[fr]" in text for text in page_texts(english))
    assert any("[fr] The dataset covers 2022 to 2025." in n for n in body_notes(french))
    i18n.set_language_provider(lambda: "fr")
    french_data = open_page(french, "data")
    i18n.set_language_provider(lambda: "en")
    english_data = open_page(english, "data")
    names = {*SHOWN_NAMES.values(), *(r.title for r in REFERENCES.values())}
    quotes = {
        text for g in SOURCE_GROUPS for text in (g.heading, docs_links(g.definition))
    }
    assert {t for t in page_texts(french_data) if "[fr]" not in t} - names == quotes
    assert not any("[fr]" in t for t in page_texts(english_data))
    french_definitions = pd.concat(
        t.value for t in french_data.table if "[fr] Meaning" in t.value.columns
    ).set_index("[fr] Code")
    assert french_definitions.loc["official", "[fr] Meaning"].startswith("[fr] ")
    assert [list(t.value.columns) for t in french_data.table[-2:]] == [
        ["[fr] Source", "[fr] Terms today", "[fr] Checked"],
        ["[fr] Source", "[fr] Reason", "[fr] Checked"],
    ]
    french_steps = table_with(french_data, "Filters", {"Step", "Rows left"}).value
    assert all(step.startswith("[fr] ") for step in french_steps["Step"])
    table = table_with(
        french_data, "Sources", {"Short name", "Licence"}
    ).value.set_index("Short name")
    assert table.loc["CEDB", "Update"] == "[fr] Monthly refresh"
    assert (
        table.loc["CEDB", "Licence"]
        == "[fr] Non-commercial use, by written permission of 2 December 2026"
    )
    assert table.loc["Leiden", "Licence"] == "CC BY 4.0"
    i18n.set_language_provider(lambda: "fr")
    french_countries = open_page(french, "countries")
    assert [text for text in page_texts(french_countries) if "[fr]" not in text] == []
    i18n.set_language_provider(lambda: "fr")
    french_map = open_page(french, "map")
    i18n.set_language_provider(lambda: "en")
    english_map = open_page(english, "map")
    assert [text for text in page_texts(french_map) if "[fr]" not in text] == []
    assert not any("[fr]" in text for text in page_texts(english_map))
    i18n.set_language_provider(lambda: "fr")
    french_page = open_page(french, "credits")
    i18n.set_language_provider(lambda: "en")
    english_page = open_page(english, "credits")
    assert [text for text in page_texts(french_page) if "[fr]" not in text] == []
    english_entries = credit_entries(english_page)
    assert any(
        "Non-commercial use, by written permission" in e for e in english_entries
    )
    assert credit_entries(french_page) == [
        entry.replace("Licence:", "[fr] Licence\u00a0:")
        .replace("Citation:", "[fr] Citation\u00a0:")
        .replace("Non-commercial use", "[fr] Non-commercial use")
        for entry in english_entries
    ]
    i18n.set_language_provider(lambda: "fr")
    french_about = open_page(french, "about")
    i18n.set_language_provider(lambda: "en")
    english_about = open_page(english, "about")
    assert [t for t in page_texts(french_about) if "[fr]" not in t] == []
    assert not any("[fr]" in t for t in page_texts(english_about))
    assert "[fr] Maintainer: Samy Antoine SAAD" in " ".join(
        md.value for md in french_about.markdown
    )
    i18n.set_language_provider(lambda: "fr")
    french_incidents = open_page(french, "events")
    i18n.set_language_provider(lambda: "en")
    english_incidents = open_page(english, "events")
    assert [t for t in page_texts(french_incidents) if "[fr]" not in t] == []
    assert not any("[fr]" in t for t in page_texts(english_incidents))
    assert french_incidents.text_input(key="search").placeholder.startswith("[fr] ")


THANKS = (
    "The data on this site comes from the teams below. The project thanks them "
    "for their work and for the right to reuse it."
)


def credits_page_text(at: AppTest) -> str:
    """Open the Credits page and return the text of its entries."""
    return " ".join(credit_entries(open_page(at, "credits")))


def credit_entries(at: AppTest) -> list[str]:
    """The Markdown of each entry of the Credits page, after the thank-you line."""
    return [md.value for md in at.markdown if md.value.startswith("**[")]


def test_the_credits_page_thanks_then_lists_the_sources_and_references(
    sample_data_dir,
):
    at = open_page(run_app(), "credits")

    assert [title.value for title in at.title] == ["Credits"]
    assert at.markdown[0].value == THANKS
    entries = credit_entries(at)
    assert [entry.split("**")[1] for entry in entries] == [
        f"[{EODI_SHOWN}](https://droneobservatory.eu)",
        f"[{LEIDEN_SHOWN}]({SOURCES['leiden'].homepage})",
        "[GeoNames populated places (cities500)](https://www.geonames.org)",
        "[MISP galaxy, threat-actor cluster](https://github.com/MISP/misp-galaxy)",
    ]
    assert entries[0].endswith(
        f"Licence: CC BY 4.0  \nCitation: {SOURCES['eodi'].citation}"
    )
    assert (
        "Licence: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)"
        in entries[3]
    )


def test_a_filter_and_lang_stay_in_the_address_after_a_switch_to_another_page(
    sample_data_dir, marked_french_catalogue, language
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params.update({"lang": "fr", "sources": "leiden"})
    at.run()
    i18n.set_language_provider(lambda: "fr")
    assert at.multiselect(key="sources").value == ["leiden"]

    open_page(at, "credits")

    assert at.multiselect(key="sources").value == ["leiden"]
    assert at.query_params == {"lang": "fr", "sources": "leiden"}
    assert at.markdown[0].value == f"[fr] {THANKS}"


def test_an_address_with_no_lang_gets_none_after_a_switch(
    sample_data_dir, marked_french_catalogue, language
):
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params["sources"] = "leiden"
    at.run()

    open_page(at, "credits")

    assert at.multiselect(key="sources").value == ["leiden"]
    assert at.query_params == {"sources": "leiden"}


def test_a_link_under_the_sources_table_opens_the_credits_page(sample_data_dir):
    at = open_page(run_app(), "data")

    (link,) = [i for i in page_links(at) if i.proto.label == "Credits"]
    assert link.proto.page == "credits"
    assert not any(s.citation in captions(at) for s in SOURCES.values())
    assert [title.value for title in at.title] == ["Data and method"]
    assert open_page(at, link.proto.page).markdown[0].value == THANKS


def test_the_about_page_has_no_dataset_line_and_links_the_data_page_and_the_credits_page(
    sample_data_dir,
):
    at = open_page(run_app(), "about")

    text = " ".join(md.value for md in at.markdown)
    assert [title.value for title in at.title] == ["About"]
    assert "Maintainer: Samy Antoine SAAD" in text
    assert "(https://github.com/tryph0n/hybrid-tracker/blob/main/LICENSE)" in text
    assert "on the Hub as" not in text
    assert 'in the section "Published datasets" of the page Data and method.' in text
    assert "Pull requests are not accepted" in text
    assert "(https://github.com/tryph0n/hybrid-tracker/issues/new/choose)" in text
    assert "(https://github.com/tryph0n/hybrid-tracker/blob/main/SECURITY.md)" in text
    data_link, credits_link = page_links(at)
    assert (data_link.proto.label, data_link.proto.page) == ("Data and method", "data")
    assert (credits_link.proto.label, credits_link.proto.page) == (
        "Credits",
        "credits",
    )


CHOICE_HINT = (
    "Choose a line of the table to see what each source records. "
    "With the keyboard, move to the line and press Shift+Space."
)


def choose(at: AppTest, *positions: int) -> AppTest:
    """Set the selection of the Incidents table, as a click on its lines gives it.

    `AppTest` cannot click a line of `st.dataframe`; it sets the selection state
    of the table through its key. The click itself is checked in a browser.
    """
    at.session_state["incidents_table"] = {
        "selection": {"rows": list(positions), "columns": [], "cells": []}
    }
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def panel_texts(at: AppTest) -> list[str]:
    return [m.value for m in at.markdown if "(also counts the sources" in m.value]


def test_a_chosen_line_shows_the_count_the_source_blocks_all_fields_and_link_buttons(
    sample_data_dir,
):
    link_incidents(**{"leiden:K": {"url": None}})
    at = open_page(run_app(), "events")
    assert [i.value for i in at.info] == [CHOICE_HINT]
    assert not panel_texts(at)
    position = list(incident_table(at)["title"]).index(BROGEL_TITLE)

    choose(at, position)

    assert panel_texts(at) == [
        "2 records from 2 sources (also counts the sources outside the filters)"
    ]
    assert [i.value for i in at.info] == [CHOICE_HINT]
    blocks = [t.value for t in at.table if "Source" in t.value.index]
    assert len(blocks) == 2
    assert [b.loc["Source", "value"] for b in blocks] == [
        "EODI",
        "Leiden",
    ]
    assert blocks[0].loc["What", "value"] == BROGEL_TITLE
    assert blocks[1].loc["What", "value"] == LEIDEN_ONLY["leiden:K"]
    assert blocks[1].loc["Country", "value"] == r"Belgium\, Sweden"
    assert blocks[0].loc["Country", "value"] == "Belgium"
    assert blocks[1].loc["Status", "value"] == "Confirmed"

    (expander,) = [e for e in at.expander if e.label == "All fields"]
    assert not expander.proto.expanded
    stored = next(t.value for t in at.table if "`event_status`" in t.value.index)
    assert list(stored.index) == [f"`{c}`" for c in PUBLISHED_COLUMNS]
    assert stored.index.name == "Field"
    assert list(stored.columns) == [
        "EODI",
        "Leiden",
    ]
    assert stored.loc["`event_status`", "Leiden"] == "confirmed"
    assert stored.loc["`countries`", "Leiden"] == "BE\\;SE"
    eodi_url = read_events("eodi").set_index("event_id").loc[BROGEL_EODI, "url"]
    assert [(b.proto.label, b.proto.url) for b in at.get("link_button")] == [
        ("Open the source page", eodi_url)
    ]


def test_an_incident_with_two_records_of_one_source_names_and_links_each_record(
    sample_data_dir, monkeypatch, tmp_path
):
    cedb = read_events("cedb").iloc[:2]
    links = ["https://example.org/first", "https://example.org/second"]
    cedb = cedb.assign(
        title=["Attack of 4 August", "Attack of 2 August"],
        date=["2026-08-04", "2026-08-02"],
        date_precision="day",
        url=links,
        cluster_id=cedb["event_id"].iloc[1],
        n_sources=1,
        is_canonical=[False, True],
    )
    others = read_all_events()
    others = others.assign(
        cluster_id=others["event_id"], n_sources=1, is_canonical=True
    )
    path = tmp_path / "with-two-records.parquet"
    pd.concat([others, cedb], ignore_index=True).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, REVISION, REVISION_DATE))
    at = open_page(run_app(), "events")
    position = list(incident_table(at)["title"]).index("Attack of 2 August")

    choose(at, position)

    assert panel_texts(at) == [
        "2 records from 1 source (also counts the sources outside the filters)"
    ]
    assert (
        "First day that the records of CEDB give: 2026-08-02. Last day: 2026-08-04."
    ) in [m.value for m in at.markdown]
    blocks = [t.value for t in at.table if "Source" in t.value.index]
    assert [b.loc["What", "value"] for b in blocks] == [
        "Attack of 2 August",
        "Attack of 4 August",
    ]
    stored = next(t.value for t in at.table if "`event_status`" in t.value.index)
    assert list(stored.columns) == ["CEDB, record 1", "CEDB, record 2"]
    assert [b.proto.url for b in at.get("link_button")] == links[::-1]


def scroll_frames(at: AppTest) -> list[str]:
    """The HTML of each frame that moves the page, as the last run drew them."""
    return [frame.proto.srcdoc for frame in at.get("iframe")]


def test_the_frame_that_moves_the_page_is_sent_only_after_a_new_choice(
    sample_data_dir,
):
    at = open_page(run_app(), "events")
    assert len(incident_table(at)) >= 2
    assert scroll_frames(at) == []

    choose(at, 0)
    (first,) = scroll_frames(at)
    at.run()
    assert scroll_frames(at) == []

    choose(at, 1)
    (second,) = scroll_frames(at)
    assert second != first
    at.run()
    assert scroll_frames(at) == []

    choose(at)
    assert scroll_frames(at) == []
    assert panel_texts(at) == []

    choose(at, 1)
    (again,) = scroll_frames(at)
    assert again not in (first, second)


def test_the_html_of_the_frame_holds_no_style():
    assert "style" not in page_incidents.scroll_html(1).lower()


def draw_one_panel() -> None:
    import pandas as pd

    from app import page_incidents
    from tracker.display.views import PANEL_WORDS, PUBLISHED_COLUMNS, incident_panel

    columns = [*PUBLISHED_COLUMNS, *PANEL_WORDS.values()]
    row = {c: f"{c}-x" for c in columns} | {
        "source": "eodi",
        "cluster_id": "a",
        "n_sources": 1,
        "n_records": 1,
        "date": pd.Timestamp("2025-10-04"),
        "end_date": pd.NaT,
        "date_precision": "day",
        "geo_precision": "exact",
        "lat": 50.45,
        "lon": 4.5,
        "actor_name": None,
        "is_canonical": True,
    }
    page_incidents.draw_panel(
        incident_panel(pd.DataFrame({"cluster_id": ["a"]}), pd.DataFrame([row]), [0])
    )


@pytest.mark.parametrize(
    ("lang", "lat", "lon"), [("en", r"50\.45", r"4\.5"), ("fr", r"50\,45", r"4\,5")]
)
def test_the_panel_writes_the_coordinates_in_the_page_language_and_all_fields_as_stored(
    sample_data_dir, marked_french_catalogue, language, lang, lat, lon
):
    language(lang)
    at = AppTest.from_function(draw_one_panel, default_timeout=30).run()

    assert not at.exception, [error.value for error in at.exception]
    block, stored = (t.value for t in at.table)
    words = dict(zip(block.index, block["value"], strict=True))
    assert [v for k, v in words.items() if k.endswith("atitude")] == [lat]
    assert [v for k, v in words.items() if k.endswith("ongitude")] == [lon]
    assert (stored.loc["`lat`"].iloc[0], stored.loc["`lon`"].iloc[0]) == (
        r"50\.45",
        r"4\.5",
    )


@pytest.mark.parametrize("lang, mark", [("en", ""), ("fr", "[fr] ")])
def test_the_panel_shows_the_word_of_each_precision_and_all_fields_the_stored_value(
    sample_data_dir, marked_french_catalogue, language, lang, mark
):
    language(lang)
    at = AppTest.from_function(draw_one_panel, default_timeout=30).run()

    assert not at.exception, [error.value for error in at.exception]
    block, stored = (t.value for t in at.table)
    words = dict(zip(block.index, block["value"], strict=True))
    assert words[f"{mark}Place precision"].replace("\\", "") == f"{mark}Exact"
    assert words[f"{mark}Date precision"].replace("\\", "") == f"{mark}Day"
    assert (
        stored.loc["`geo_precision`"].iloc[0],
        stored.loc["`date_precision`"].iloc[0],
    ) == ("exact", "day")


SHARED_FIELDS = (
    "date",
    "countries",
    "place",
    "domain",
    "category",
    "drone_presence",
    "attribution",
    "actors",
    "attributed_by",
)


def draw_panel_and_table() -> None:
    import pandas as pd
    from test_app import draw_one_panel

    from app import blocks
    from app.blocks import INCIDENT_FIELDS

    draw_one_panel()
    row = {column: [f"{column}-x"] for column in INCIDENT_FIELDS}
    row["date"] = row["end_date"] = [pd.Timestamp("2025-10-04")]
    row["date_precision"] = ["day"]
    blocks.incident_table(
        pd.DataFrame(row), [], "Incidents", columns=list(INCIDENT_FIELDS)
    )


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_detail_the_incident_table_and_the_hover_give_one_word_to_each_shared_field(
    sample_data_dir, marked_french_catalogue, language, lang
):
    from app.blocks import INCIDENT_FIELDS
    from tracker.display.views import PANEL_WORDS

    language(lang)
    at = AppTest.from_function(draw_panel_and_table, default_timeout=30).run()
    assert not at.exception, [error.value for error in at.exception]
    block = at.table[0].value
    detail = {
        value.replace("\\", ""): word
        for word, value in zip(block.index, block["value"], strict=True)
    }
    config = json.loads(at.dataframe[0].proto.columns)
    column_of = {field: column for column, field in INCIDENT_FIELDS.items()}
    hover_row = pd.Series(
        {
            "date": pd.Timestamp("2025-10-04"),
            "date_precision": "day",
            "place": "p",
            "category_label": "c",
            "drone_presence_label": "d",
            "attribution_label": "a",
            "attributed_by_label": "b",
            "actor_names": "n",
            "geo_precision": "exact",
            "title": "t",
        }
    )
    hover = charts.incident_hover(hover_row, ["Air", "Cyber"]).split("<br>")

    for field in SHARED_FIELDS:
        word = config[column_of[field]]["label"]
        stored = {"date": "2025-10-04"}.get(field, f"{PANEL_WORDS.get(field, field)}-x")
        assert detail[stored] == word, field
        if field != "countries":
            assert any(
                re.match(f"{re.escape(word)}\\u00a0?:", line) for line in hover
            ), field


def test_the_count_of_the_panel_keeps_a_source_that_the_filters_leave_out(
    sample_data_dir,
):
    link_incidents()
    at = open_page(run_app(), "events")
    at.multiselect(key="sources").set_value(["leiden"]).run()
    open_page(at, "events")
    position = list(incident_table(at)["title"]).index(LEIDEN_ONLY["leiden:K"])

    choose(at, position)

    assert panel_texts(at) == [
        "2 records from 2 sources (also counts the sources outside the filters)"
    ]
    assert [
        t.value.loc["Source", "value"] for t in at.table if "Source" in t.value.index
    ] == ["Leiden"]


def map_at(**address: str) -> AppTest:
    """The Geography page opened from an address that holds these parameters."""
    at = AppTest.from_file(str(APP), default_timeout=30)
    for key, value in address.items():
        at.query_params[key] = value
    at._page_hash = calc_hash("map")
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def split_line_of(at: AppTest) -> str:
    return next(md.value for md in at.markdown if " incident" in md.value[:20])


def test_the_sidebar_period_changes_the_split_line_of_the_map_and_the_address(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    link_incidents(
        **{BROGEL_EODI: {"date": "2026-11-27"}, "leiden:K": {"date": "2026-08-24"}}
    )
    at = run_map()
    assert at.selectbox(key="period").value == "all"
    all_time = split_line_of(at)

    at.selectbox(key="period").set_value("30d").run()

    assert not at.exception
    assert at.query_params["period"] == "30d"
    assert split_line_of(at).startswith("1 incident:")
    assert split_line_of(at) != all_time

    at.selectbox(key="period").set_value("90d").run()

    assert at.query_params["period"] == "90d"
    at.selectbox(key="period").set_value("all").run()
    assert "period" not in at.query_params
    assert split_line_of(at) == all_time


def test_an_address_with_a_period_opens_the_map_with_the_sidebar_period_and_one_month_note(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    at = map_at(period="30d")

    assert at.selectbox(key="period").value == "30d"
    assert len(month_notes(at)) == 1
    assert not [
        leaf
        for leaf in page_leaves(at)
        if leaf.type == "caption" and MONTH_NOTE in leaf.value
    ]
    types = [leaf.type for leaf in page_leaves(map_at())]
    assert types[types.index("title") + 1 : types.index("header")] == [
        "caption",
        "caption",
    ]
    assert not month_notes(map_at())


def test_the_countries_link_under_the_countries_note_opens_the_countries_page_with_the_filters(
    sample_data_dir,
):
    countries_hash = calc_hash("countries")
    without_lang = map_at(sources="eodi")
    link = page_links(without_lang)[-1].proto
    assert link.label == "Rank countries"
    assert (link.page_script_hash, link.query_string) == (
        countries_hash,
        "sources=eodi",
    )
    elements = page_nodes(without_lang)
    assert elements[-1].type == "page_link"
    assert elements[-2].value.startswith("Incidents per country, states of the Euro")

    with_lang = map_at(sources="eodi", lang="en")
    link = page_links(with_lang)[-1].proto
    assert (link.page_script_hash, link.query_string) == (
        countries_hash,
        "sources=eodi&lang=en",
    )


def test_the_map_page_says_that_no_incident_matches_the_filters_and_stops(
    sample_data_dir,
):
    at = run_map()
    at.multiselect(key="sources").set_value([]).run()

    assert not at.exception
    assert [title.value for title in at.title] == ["Geography"]
    assert at.info[0].value == STOPPED
    assert drawn_after_the_message(at) == []
    assert not at.get("plotly_chart")
    assert not page_links(at)


def overview_at(theme: str = "light", **address: str) -> AppTest:
    """The Overview page opened from an address that holds these parameters."""
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.context["theme"] = theme
    for key, value in address.items():
        at.query_params[key] = value
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def test_the_overview_figures_count_each_window_and_show_the_change(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    spare = [
        event_id
        for event_id in read_events("eodi")["event_id"]
        if event_id not in (BROGEL_EODI, VILNIUS_EODI)
    ]
    link_incidents(
        **{
            BROGEL_EODI: {"date": "2026-11-27"},
            spare[0]: {"date": "2026-10-20"},
            spare[1]: {"date": "2026-10-25"},
        }
    )
    at = run_app()

    tiles = {tile.label: tile for tile in at.metric}
    assert (tiles["Last 30 days"].value, tiles["Last 30 days"].delta) == ("1", "-1")
    assert tiles["Last 30 days"].proto.color == MetricProto.MetricColor.GRAY
    cells = {cell.metric[0].label: cell for cell in at.grid[0].children.values()}
    assert cells["Last 30 days"].caption[0].value == "vs. prior 30 days"
    assert tiles["Incidents"].value == "18"
    assert "Compared with the 30 days before" in tiles["Last 30 days"].help
    assert "counts in a window only if that date falls" not in captions(at)


def test_the_overview_caption_of_the_last_30_days_shows_for_a_month_dated_event(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    link_incidents(**{BROGEL_EODI: {"date": "2026-11-01", "date_precision": "month"}})

    at = run_app()

    assert "counts in a window only if that date falls" in captions(at)
    top = top_of_page(at)
    figures = next(
        n for n, element in enumerate(top) if element.type == "grid_container"
    )
    assert "counts in a window only if that date falls" in top[figures + 1].value
    assert top[figures + 2].value.startswith(("Last refreshed", "Refresh time"))


def test_the_overview_refresh_line_gives_the_time_and_the_number_of_sources(
    sample_data_dir, monkeypatch
):
    runs = [
        ("2026-11-26T03:00:00+00:00", "eodi", "2026-11-26T02:00:00+00:00"),
        ("2026-11-26T03:00:00+00:00", "leiden", "2026-11-26T02:30:00+00:00"),
    ]
    quality = pd.DataFrame(runs, columns=["run_at", "source", "last_fetch_at"])
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)

    at = run_app()

    assert "Last refreshed 2026-11-26 02:30 UTC. Data from 2 sources." in captions(at)


def test_the_overview_says_that_the_refresh_time_is_unknown_without_a_quality_table(
    sample_data_dir,
):
    at = run_app()

    assert "Refresh time unknown (no quality table). Data from 2 sources." in captions(
        at
    )


WHERE_TILE_KINDS = [
    "grid_container",
    *["flex_container", "flex_container", "flex_container", "metric", "page_link"] * 4,
]
"""The elements of the row of the four tiles of the Where section of the Geography page."""


HEADLINE_FIGURES = {
    "Incidents",
    "Last 30 days",
    "Countries affected",
    "Officially attributed",
}
"""The labels of the four headline figures, which a link follows as it follows a count tile."""


def count_tile_pairs(at: AppTest) -> list[tuple]:
    """Each count tile of a page in page order, as its figure and its page link."""
    elements = list(at.main)
    return [
        (element, elements[n + 1])
        for n, element in enumerate(elements)
        if element.type == "metric"
        and elements[n + 1].type == "page_link"
        and element.label not in HEADLINE_FIGURES
    ]


def tiles_of(at: AppTest) -> list[tuple[str, str, str]]:
    """The count tiles of a page in page order: label, count and query string of the link."""
    return [
        (figure.label, figure.value, link.proto.query_string)
        for figure, link in count_tile_pairs(at)
    ]


def tile_link_labels(at: AppTest) -> list[str]:
    """The label of the link of each count tile of a page, in page order."""
    return [link.proto.label for _, link in count_tile_pairs(at)]


def overview_links(at: AppTest) -> list:
    """The page links of a page in page order, as their messages."""
    return [item.proto for item in page_links(at)]


def test_the_overview_draws_its_blocks_in_order_and_opens_only_four_pages(
    sample_data_dir,
):
    at = overview_at(sources="eodi")

    assert not [md for md in at.markdown if md.value == "**Explore**"]
    assert sorted(item.page_script_hash for item in overview_links(at)) == sorted(
        [calc_hash("map"), calc_hash("countries"), calc_hash("actors")]
        + [calc_hash("countries")]
        + [calc_hash("events")] * (len(tiles_of(at)) + 3)
    )
    top = top_of_page(at)
    figures = next(
        n for n, element in enumerate(top) if element.type == "grid_container"
    )
    assert [element.type for element in top[figures:]] == [
        "grid_container",
        "caption",
        "header",
        "grid_container",
        "page_link",
        "header",
        "space",
        "dataframe",
        "caption",
        "page_link",
        "flex_container",
        "expander",
        "flex_container",
        "expander",
        "flex_container",
        "caption",
    ]
    assert top[figures + 1].value.startswith(("Last refreshed", "Refresh time"))
    assert top[figures + 2].value == "Place given by the sources"
    assert top[figures + 4].proto.label == "See them on the map (Geography)"
    assert top[figures + 5].value == "Latest incidents"
    card = top[figures + 10]
    assert card.proto.flex_container.border
    assert card.children[0].value == "Incidents per month"
    assert top[figures + 11].label == "Incidents per month, as a table"
    domains = top[figures + 12]
    assert domains.proto.flex_container.border
    assert domains.children[0].value == "Incidents per domain"
    assert top[figures + 13].label == "Incidents per domain, as a table"
    assert [child.type for child in top[figures + 14].children.values()] == [
        "column",
        "column",
    ]
    left, right = top[figures + 14].children.values()
    assert next(iter(left.children.values())).value.startswith("Countries affected")
    assert next(iter(right.children.values())).value.startswith(
        "States named by the sources"
    )
    assert top[figures + 15].value.startswith("Each bar is the share")
    assert [tile[0] for tile in tiles_of(at)] == ["At a place", "In a country only"]
    assert len(at.get("plotly_chart")) == 2
    assert "Where" not in [header.value for header in at.main.header]
    assert not [md for md in at.markdown if re.match(r"[\d,]+ incidents?: ", md.value)]


def test_the_overview_links_to_the_geography_page_with_the_filters_and_lang_only_from_the_address(
    sample_data_dir,
):
    def map_link(at: AppTest):
        (link,) = [
            item
            for item in overview_links(at)
            if item.page_script_hash == calc_hash("map")
        ]
        return link

    without_lang = map_link(overview_at(sources="eodi"))
    assert (without_lang.label, without_lang.icon, without_lang.query_string) == (
        "See them on the map (Geography)",
        ":material/map:",
        "sources=eodi",
    )
    assert map_link(overview_at(sources="eodi", lang="en")).query_string == (
        "sources=eodi&lang=en"
    )


def test_the_overview_without_coordinates_draws_no_notice_and_still_the_tiles(
    sample_data_dir,
):
    at = overview_at(sources="leiden")

    assert not info_texts(at)
    assert "Sources with and without coordinates" not in [
        block.label for block in at.expander
    ]
    assert tiles_of(at)[0][0] == "In a country only"


def incidents_link_of(at: AppTest):
    """The link "All incidents" under the latest incidents.

    The figure Incidents has the same link, so it is the last of the two.
    """
    links = [
        item
        for item in overview_links(at)
        if item.page_script_hash == calc_hash("events")
        and item.label == "All incidents"
    ]
    assert len(links) == 2
    assert links[0] == links[1]
    return links[1]


def test_the_latest_incidents_end_with_one_incidents_link_that_opens_the_full_list_with_the_filters_and_lang_only_from_the_address(
    sample_data_dir,
):
    without_lang = overview_at(sources="eodi")
    link = incidents_link_of(without_lang)
    assert (link.label, link.icon, link.query_string) == (
        "All incidents",
        ":material/list:",
        "sources=eodi&where=all",
    )
    without_lang.multiselect(key="countries").set_value(["DE", "BE"]).run()
    assert incidents_link_of(without_lang).query_string == (
        "sources=eodi&countries=DE&countries=BE&where=all"
    )

    with_lang = overview_at(sources="eodi", lang="en")
    assert incidents_link_of(with_lang).query_string == "sources=eodi&lang=en&where=all"


DATE_RULE = (
    "An incident with a date known to the month or year only shows the month or the "
    "year, and stands at the 1st of the month or 1 January in the order."
)


@pytest.mark.parametrize(
    ("domains", "incidents", "caption"),
    [
        (["espionage"], 1, f"The incident with the newest date. {DATE_RULE}"),
        (
            ["espionage", "sabotage"],
            2,
            f"The 2 incidents with the newest dates, newest first, one line for each incident. {DATE_RULE}",
        ),
        (
            [],
            5,
            f"The 5 incidents with the newest dates, newest first, one line for each incident. {DATE_RULE}",
        ),
    ],
    ids=["one", "fewer than five", "five"],
)
def test_the_caption_of_the_latest_incidents_gives_the_number_of_rows_of_the_table(
    sample_data_dir, domains, incidents, caption
):
    at = overview_at()
    if domains:
        at.multiselect(key="domains").set_value(domains).run()

    table = table_with(at, "latest incidents", {"date", "title", "country_names"})
    assert len(table.value) == incidents
    assert caption in [c.value for c in at.caption]


def without_the_total(page, tiles: list) -> list:
    """The tiles that a page draws: the Overview has no tile "All incidents", the figure Incidents is its total."""
    return tiles if page is map_at else tiles[1:]


@pytest.mark.parametrize("page", [map_at, overview_at], ids=["map", "overview"])
def test_the_where_tiles_come_in_the_order_of_the_split_line_each_with_its_count_and_one_link(
    sample_data_dir, page
):
    at = page()

    assert tiles_of(at) == without_the_total(
        page,
        [
            ("All incidents", "18", "where=all"),
            ("At a place", "8", "where=located"),
            ("In a country only", "9", "where=country"),
            ("At sea only", "1", "where=none"),
        ],
    )
    links = [link.proto for _, link in count_tile_pairs(at)]
    assert [link.label for link in links] == without_the_total(
        page,
        [
            "All incidents",
            "At a place",
            "In a country only",
            "At sea only",
        ],
    )
    assert {link.icon for link in links} == {":material/list:"}
    assert {link.page_script_hash for link in links} == {calc_hash("events")}


@pytest.mark.parametrize("page", [map_at, overview_at], ids=["map", "overview"])
def test_the_where_tiles_carry_the_filters_and_lang_only_from_the_address(
    sample_data_dir, page
):
    without_lang = page(sources="eodi")
    assert [query for _, _, query in tiles_of(without_lang)] == without_the_total(
        page, [f"sources=eodi&where={code}" for code in ("all", "located", "country")]
    )
    without_lang.multiselect(key="countries").set_value(["DE", "BE"]).run()
    assert [query for _, _, query in tiles_of(without_lang)] == without_the_total(
        page,
        [
            f"sources=eodi&countries=DE&countries=BE&where={code}"
            for code in ("all", "located")
        ],
    )

    with_lang = page(sources="eodi", lang="en")
    assert [query for _, _, query in tiles_of(with_lang)] == without_the_total(
        page,
        [
            f"sources=eodi&lang=en&where={code}"
            for code in ("all", "located", "country")
        ],
    )


@pytest.mark.parametrize("page", [map_at, overview_at], ids=["map", "overview"])
def test_a_part_with_no_incident_has_no_tile_and_the_others_keep_their_own(
    sample_data_dir, page
):
    at = page()
    at.multiselect(key="domains").set_value(["espionage"]).run()

    assert tiles_of(at) == without_the_total(
        page,
        [
            ("All incidents", "1", "domains=espionage&where=all"),
            ("At sea only", "1", "domains=espionage&where=none"),
        ],
    )


@pytest.mark.parametrize("page", [map_at, overview_at], ids=["map", "overview"])
def test_the_tile_of_the_incidents_with_no_country_says_no_country_when_not_all_are_at_sea(
    sample_data_dir, page
):
    add_incidents_with_no_country()

    at = page(sources="leiden")
    assert tiles_of(at)[-1] == (
        "With no country",
        "3",
        "sources=leiden&where=none",
    )
    assert tile_link_labels(at)[-1] == "With no country"
    assert (
        incidents_at(sources="leiden")
        .segmented_control(key="where")
        .format_func("none")
        == "With no country"
    )
    assert "no point on the map and no country" in next(
        m.help for m in at.metric if m.label == "With no country"
    )


def test_the_navigation_menu_is_in_the_top_header(sample_data_dir, monkeypatch):
    positions = []
    real = st.navigation

    def spy(pages, **options):
        positions.append(options.get("position"))
        return real(pages, **options)

    monkeypatch.setattr(st, "navigation", spy)

    overview_at()

    assert positions == ["top"]


def spy_on_the_pages(monkeypatch):
    """Record the options of each `st.Page` and each `st.set_page_config` of the app.

    Returns:
        The options of the pages by address path, and the list of the options of
        the page configurations, in the order of the calls.
    """
    pages, configs = {}, []
    real_page, real_config = st.Page, st.set_page_config

    def page(*args, **options):
        pages[options["url_path"]] = options
        return real_page(*args, **options)

    def config(**options):
        configs.append(options)
        return real_config(**options)

    monkeypatch.setattr(st, "Page", page)
    monkeypatch.setattr(st, "set_page_config", config)
    return pages, configs


def test_the_menu_has_six_entries_and_the_credits_about_and_privacy_pages_open_from_their_address(
    sample_data_dir, monkeypatch
):
    pages, _ = spy_on_the_pages(monkeypatch)
    run_app()

    hidden = {
        path for path, options in pages.items() if options.get("visibility") == "hidden"
    }
    assert set(pages) == set(PAGE_PATHS)
    assert hidden == {"credits", "about", "privacy"}
    assert set(pages) - hidden == {
        "overview",
        "map",
        "countries",
        "actors",
        "events",
        "data",
    }


def document_titles(at, pages, configs, provider=None):
    """Open each page and give the document title that the run set, by address path."""
    titles = {}
    for path in pages:
        configs.clear()
        if provider:
            i18n.set_language_provider(provider)
        open_page(at, "" if pages[path].get("default") else path)
        titles[path] = configs[-1]["page_title"]
    return titles


def test_the_document_title_is_the_page_title_then_the_site_name_and_the_overview_has_the_site_name_alone(
    sample_data_dir, monkeypatch
):
    pages, configs = spy_on_the_pages(monkeypatch)
    at = run_app()

    assert document_titles(at, pages, configs) == {
        "overview": "Europe Hybrid Incidents Tracker",
        "map": "Geography - Europe Hybrid Incidents Tracker",
        "countries": "Countries affected - Europe Hybrid Incidents Tracker",
        "actors": "Actors - Europe Hybrid Incidents Tracker",
        "events": "Incidents - Europe Hybrid Incidents Tracker",
        "data": "Data and method - Europe Hybrid Incidents Tracker",
        "credits": "Credits - Europe Hybrid Incidents Tracker",
        "about": "About - Europe Hybrid Incidents Tracker",
        "privacy": "Data and privacy - Europe Hybrid Incidents Tracker",
    }


def test_the_document_title_is_in_the_language_of_the_session(
    sample_data_dir, marked_french_catalogue, language, monkeypatch
):
    pages, configs = spy_on_the_pages(monkeypatch)
    at = run_app("fr")

    titles = document_titles(at, pages, configs, lambda: "fr")

    assert titles["overview"] == "Europe Hybrid Incidents Tracker"
    assert titles["map"] == "[fr] Geography - Europe Hybrid Incidents Tracker"


def test_each_run_draws_the_logo_and_sets_the_favicon_from_files_of_the_static_folder(
    sample_data_dir, monkeypatch
):
    _, configs = spy_on_the_pages(monkeypatch)
    logos = []
    header_icons = []
    real_logo = st.logo

    def logo(image, **options):
        logos.append(image)
        header_icons.append(options["icon_image"])
        return real_logo(image, **options)

    monkeypatch.setattr(st, "logo", logo)

    run_app()

    icons = [options["page_icon"] for options in configs if "page_icon" in options]
    assert [path.name for path in logos] == ["logo.svg"]
    assert [path.name for path in icons] == ["favicon.svg"]
    assert logos[0].is_absolute() and logos[0].is_file()
    assert icons[0].is_absolute() and icons[0].is_file()
    assert header_icons == icons


def fetch_dated(monkeypatch, day: str) -> None:
    """Serve the sample data as the revision of this date."""
    real = hub.fetch

    def fetch(revision):
        path, commit, _ = real(revision)
        return path, commit, day

    monkeypatch.setattr(hub, "fetch", fetch)


def test_the_overview_timeline_fades_its_last_bar_and_says_why_in_the_figure_and_the_note(
    sample_data_dir, monkeypatch
):
    fetch_dated(monkeypatch, "2026-09-30")
    at = run_app()

    fig = chart(at, 0)
    faded = [
        pd.Timestamp(x)
        for trace in fig.data
        for x, opacity in zip(trace.x, trace.marker.opacity, strict=True)
        if opacity == 0.5
    ]
    assert faded
    assert set(faded) == {pd.Timestamp("2026-09-01")}
    assert any(
        "The lighter last bar counts the incidents up to 2026-09-30" in note
        for note in body_notes(at)
    )


def test_a_new_date_of_the_data_replaces_the_cached_timeline(
    sample_data_dir, monkeypatch
):
    fetch_dated(monkeypatch, "2026-09-30")
    first = chart(run_app(), 0)
    fetch_dated(monkeypatch, "2026-11-26")
    cache.read_hub.clear()
    second = chart(run_app(), 0)

    assert any(0.5 in (trace.marker.opacity or ()) for trace in first.data)
    assert all(
        trace.marker.opacity is None or set(trace.marker.opacity) == {1}
        for trace in second.data
    )


def test_no_module_of_the_app_ends_the_run():
    """The entry point draws the footer after the page, so no page may call `st.stop`."""
    sources = [*(ROOT / "src").rglob("*.py")]
    assert sources
    assert [path for path in sources if "st.stop(" in path.read_text("utf-8")] == []


def main_leaves(at: AppTest) -> list:
    """Every element of the main area, in the order drawn, containers opened."""
    leaves = []

    def walk(block) -> None:
        for index in sorted(block.children):
            child = block.children[index]
            if isinstance(child, TreeBlock):
                walk(child)
            else:
                leaves.append(child)

    walk(at.main)
    return leaves


def before_the_footer(elements: list) -> list:
    """The elements up to the divider that starts the footer, the one of the site."""
    divider = next((n for n, el in enumerate(elements) if el.type == "divider"), None)
    return elements if divider is None else elements[:divider]


def top_of_page(at: AppTest) -> list:
    """The elements of the main area that the page draws, before the footer."""
    return before_the_footer(list(page_column(at).children.values()))


def page_nodes(at: AppTest) -> list:
    """The main area and each element and container in it, in page order, before the footer."""
    return before_the_footer(list(at.main))


def page_leaves(at: AppTest) -> list:
    """Every element that the page draws, containers opened, before the footer."""
    return before_the_footer(main_leaves(at))


def page_links(at: AppTest) -> list:
    """The page links that the page draws, not those of the footer."""
    return [leaf for leaf in page_leaves(at) if leaf.type == "page_link"]


def drawn_after_the_message(at: AppTest) -> list[str]:
    """The type of each element that the page draws after its first message."""
    leaves = page_leaves(at)
    first = next(i for i, leaf in enumerate(leaves) if leaf.type == "info")
    return [leaf.type for leaf in leaves[first + 1 :]]


def test_the_hint_stands_under_the_place_filter_and_the_downloads_on_one_row_before_the_credits(
    sample_data_dir,
):
    at = incidents_at()
    elements = top_of_page(at)
    kinds = [
        (e.type, e.proto.flex_container.direction)
        if e.type == "flex_container"
        else e.type
        for e in elements
    ]
    start = kinds.index("button_group")

    assert kinds[start:] == [
        "button_group",
        "info",
        "space",
        "dataframe",
        ("flex_container", Block.FlexContainer.HORIZONTAL),
        "markdown",
        "markdown",
    ]
    row = elements[start + 4]
    assert [b.proto.label for b in row.children.values()] == [
        "Download selection, CC BY (CSV)",
        "Download selection, CC BY-NC (CSV)",
    ]


def test_on_a_french_page_the_country_options_are_french_names_in_french_order(
    sample_data_dir,
    marked_french_catalogue,
):
    at = run_app("fr")
    options = list(at.multiselect(key="countries").options)

    assert "États-Unis" in options
    assert options.index("États-Unis") < options.index("Ukraine")
    assert options == sorted(options, key=formats.sort_key)


def option_widgets(at: AppTest) -> list:
    """The keyed selectboxes and multiselects of the tree."""
    return [*at.selectbox, *at.multiselect]


def texts_of_value(widget) -> list[str]:
    """The texts that the widget shows for its value, read in the language of the tree."""
    positions = (
        [widget.index]
        if hasattr(widget, "index") and not hasattr(widget, "indices")
        else widget.indices
    )
    return [widget.options[position] for position in positions]


def texts_by_key(at: AppTest) -> dict[str, list[str]]:
    return {widget.key: texts_of_value(widget) for widget in option_widgets(at)}


def sent_texts(at: AppTest) -> dict[str, list[str]]:
    """The texts that each widget sent to the browser on the last run, by key."""
    return {
        widget.key: list(
            widget.proto.raw_values
            if hasattr(widget.proto, "raw_values")
            else [widget.proto.raw_value]
        )
        for widget in option_widgets(at)
        if widget.proto.set_value
    }


def switch_to_french(url_path: str, query: str):
    """Open a page in English with this query, switch to French, return the texts of both trees."""
    at = run_app("en")
    i18n.set_language_provider(lambda: "en")
    at = open_address(at, calc_hash(url_path), "lang=en&go=1&" + query)
    before = texts_by_key(at)
    at.get("segmented_control")[0].set_value("fr").run()
    assert not at.exception, [error.value for error in at.exception]
    i18n.set_language_provider(lambda: "fr")
    return before, texts_by_key(at), at


@pytest.mark.parametrize("url_path", PAGE_PATHS)
def test_each_widget_whose_text_changed_sends_its_value_again_after_a_switch(
    sample_data_dir, marked_french_catalogue, language, url_path
):
    query = "period=12m&domains=air&domains=espionage&actors=RU&countries=FI&country=FI"
    before, after, at = switch_to_french(url_path, query)

    changed = {key for key in after if after[key] != before[key]}
    assert {"period", "domains", "statuses", "attributions"} <= changed
    assert set(after) - changed == {"sources"}
    sent = sent_texts(at)
    assert changed <= set(sent)
    assert all(sent[key] == after[key] for key in changed)


def test_a_change_of_lang_in_the_address_sends_the_values_with_the_new_texts(
    sample_data_dir, marked_french_catalogue, language
):
    at = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    at = open_address(at, calc_hash("events"), "lang=fr&go=1&period=12m&actors=RU")
    i18n.set_language_provider(lambda: "fr")
    before = texts_by_key(at)
    at.query_params["lang"] = "en"
    at.run()
    i18n.set_language_provider(lambda: "en")

    after = texts_by_key(at)
    assert before["period"] == ["[fr] Last 12 months"]
    assert after["period"] == ["Last 12 months"]
    sent = sent_texts(at)
    assert {"period", "domains", "statuses", "attributions"} <= set(sent)
    assert sent["period"] == ["Last 12 months"]
    assert sent["actors"] == ["Russian Federation"]
    assert sent["statuses"] == ["Confirmed", "Reported, not confirmed"]


def test_a_run_that_changes_no_text_sends_no_value(
    sample_data_dir, marked_french_catalogue, language
):
    at = run_app("en")
    at = open_address(at, calc_hash("events"), "lang=en&go=1&period=12m&actors=RU")

    at.run()

    assert sent_texts(at) == {}


def test_the_chosen_country_is_sent_again_when_its_count_changes(
    sample_data_dir, language
):
    at = run_app("en")
    at = open_address(at, calc_hash("countries"), "lang=en&go=1&country=FI")
    first = texts_by_key(at)["country"]

    at.selectbox(key="period").set_value("30d").run()

    second = texts_by_key(at)["country"]
    assert at.query_params["country"] == "FI"
    assert first == ["Finland (1)"]
    assert second == ["Finland (0)"]
    assert sent_texts(at)["country"] == ["Finland (0)"]


def keyed_widgets_with_a_start_value():
    """Draw two keyed widgets with a start value and no session write.

    The language comes from the environment, not from `st.session_state`: AppTest
    turns the previous widget value back into its text in the test thread with
    the `format_func`, so that function needs the language of the previous run
    (`st.session_state` there gives `ValueError: 'Mer' is not in list`).
    """
    import os

    import streamlit as st

    from app import option_labels

    os.environ["OPTION_TEST_LANGUAGE"] = st.session_state["language"]
    texts = {"en": {"a": "Air", "b": "Sea"}, "fr": {"a": "Aerien", "b": "Mer"}}

    def show(code):
        return texts[os.environ["OPTION_TEST_LANGUAGE"]][code]

    option_labels.selectbox("One", ["a", "b"], index=1, key="one", format_func=show)
    option_labels.multiselect(
        "Many", ["a", "b"], default=["a"], key="many", format_func=show
    )


def test_a_widget_with_a_start_value_and_no_session_write_sends_its_value_on_the_first_switch(
    monkeypatch,
):
    monkeypatch.setenv("OPTION_TEST_LANGUAGE", "en")
    at = AppTest.from_function(keyed_widgets_with_a_start_value)
    at.session_state["language"] = "en"
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    assert not at.selectbox(key="one").proto.set_value

    at.session_state["language"] = "fr"
    at.run()

    assert at.selectbox(key="one").proto.set_value
    assert at.selectbox(key="one").proto.raw_value == "Mer"
    assert at.multiselect(key="many").proto.set_value
    assert list(at.multiselect(key="many").proto.raw_values) == ["Aerien"]

    at.run()

    assert not at.selectbox(key="one").proto.set_value
    assert not at.multiselect(key="many").proto.set_value


def test_the_front_page_shows_the_four_figures_of_the_dashboard_at_its_defaults(
    sample_data_dir, tmp_path, labels_catalogue
):
    at = run_app()
    site.build_site(
        Published(read_all_events(), REVISION, REVISION_DATE, from_snapshot=False),
        tmp_path / "site",
    )
    text = (tmp_path / "site" / "en" / "index.html").read_text(encoding="utf-8")

    on_page = {
        label: value
        for label, value in re.findall(
            r'<span class="label">([^<]*)</span> <span class="value">([^<]*)</span>',
            text,
        )
    }

    assert on_page == {
        label: metrics(at)[label]
        for label in (
            "Incidents",
            "Last 30 days",
            "Countries affected",
            "Officially attributed",
        )
    }
    assert on_page["Incidents"] == "18"


def test_the_overview_timeline_marks_a_first_bar_that_holds_only_part_of_its_month(
    sample_data_dir,
):
    at = run_app()
    at.multiselect(key="sources").set_value(["eodi"]).run()

    fig = chart(at, 0)
    hovers = [row[0] for trace in fig.data for row in trace.customdata]
    assert "<br>Counts from 2024-12-23; the period starts inside this bin." in hovers
    assert any(
        "The lighter first bar counts the incidents from 2024-12-23" in note
        for note in body_notes(at)
    )


def test_the_privacy_page_gives_the_controller_the_contact_and_the_sections_of_the_text(
    sample_data_dir,
):
    at = open_page(run_app(), "privacy")

    assert not at.exception
    assert [title.value for title in at.title] == ["Data and privacy"]
    assert [header.value for header in at.main.header] == [
        section.title for section in privacy.privacy_sections()
    ]
    text = " ".join(md.value for md in at.markdown)
    assert f"[{PRIVACY_CONTACT}](mailto:{PRIVACY_CONTACT})" in text


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_each_section_of_the_privacy_page_has_the_same_anchor_in_each_language(
    sample_data_dir, marked_french_catalogue, language, lang
):
    at = run_app(lang)
    i18n.set_language_provider(lambda: lang)
    at = open_page(at, "privacy")
    i18n.set_language_provider(lambda: "en")

    headings, anchors = zip(*section_anchors(at), strict=True)
    assert ("[fr] " in headings[0]) == (lang == "fr")
    assert list(anchors) == [
        "who-is-responsible",
        "who-receives-data-when-you-visit",
        "cookies-and-stored-values",
        "your-rights",
        "date-of-this-text",
    ]


def serve_layer(monkeypatch, *periods):
    """Serve a GNSS layer file with one cell of the shapes file in each period."""
    cells = gnss_cells.cell_ids()
    table = pd.DataFrame(
        {
            "period": list(periods),
            "first_day": date(2026, 11, 1),
            "last_day": date(2026, 11, 30),
            "h3_index": next(iter(cells)),
            "low_quality_count": 1,
            "total_aircraft_count": 8,
            "days_with_data": 2,
        }
    )
    monkeypatch.setattr(hub, "fetch_layer", lambda commit: hub.layer_ids(table, cells))


def layer_toggles(at: AppTest) -> list:
    return [t for t in at.toggle if t.key == where.LAYER_KEY]


def test_the_layer_is_off_by_default_and_the_map_has_no_layer_trace(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")

    at = run_map()

    (toggle,) = layer_toggles(at)
    assert toggle.value is False
    assert not [t for t in chart(at, 0).data if t.type == "choroplethmap"]
    assert not at.warning


def test_turning_the_layer_on_shows_the_trace_the_legend_and_the_warning_and_off_again_restores_the_map(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")
    at = run_map()
    before = at.get("plotly_chart")[0].proto.spec
    off_traces = [t.to_plotly_json() for t in chart(at, 0).data]
    off_page = (metrics(at), [h.value for h in at.subheader])

    layer_toggles(at)[0].set_value(True).run()

    assert not at.exception
    first = chart(at, 0).data[0]
    assert first.type == "choroplethmap"
    table = gnss_cells.read_table()
    small, larger = (
        charts.static_url(table[key], "") for key in ("file", "coarse_file")
    )
    assert first.geojson == small
    style = chart(at, 0).layout.map.style
    assert style["sources"]["gnss-small"]["data"] == small
    assert style["sources"]["gnss-larger"]["data"] == larger
    assert (
        style["layers"][0] == read_style(basemap(False, "en").style_file)["layers"][0]
    )
    legend = next(m.value for m in at.markdown if "strong outline" in m.value)
    assert "one aircraft-hour with low navigation quality" in legend
    assert not [m for m in at.markdown if "Low: under" in m.value]
    assert len(at.warning) == 1
    assert [t.to_plotly_json() for t in chart(at, 0).data[1:]] == off_traces
    assert (metrics(at), [h.value for h in at.subheader]) == off_page

    layer_toggles(at)[0].set_value(False).run()

    assert at.get("plotly_chart")[0].proto.spec == before
    assert not at.warning


def layer_row(block) -> bool:
    """Tell whether a block is the row that holds the toggle of the layer."""
    return block.type == "flex_container" and any(
        getattr(c, "key", None) == where.LAYER_KEY for c in block.children.values()
    )


def layer_card(at: AppTest):
    """The card of the points map when the page offers the layer."""
    (card,) = [
        block
        for block in bordered_blocks(page_column(at))
        if any(child.type == "plotly_chart" for child in block.children.values())
        and any(layer_row(child) for child in block.children.values())
    ]
    return card


def layer_card_types(at: AppTest) -> list[str]:
    """The types of the blocks of the card of the points map, in the order drawn."""
    return [child.type for child in layer_card(at).children.values()]


def layer_row_types(at: AppTest) -> list[str]:
    """The types of the blocks of the row of the toggle, in the order drawn."""
    (row,) = [c for c in layer_card(at).children.values() if layer_row(c)]
    return [child.type for child in row.children.values()]


def key_bodies(at: AppTest) -> list[str]:
    """The HTML of the entries of the key above the map."""
    return [h.proto.body for h in at.get("html") if "inline-flex" in h.proto.body]


def test_the_toggle_of_the_layer_is_between_the_heading_of_the_card_and_the_map(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")

    at = run_map()

    assert layer_card_types(at)[:3] == ["subheader", "flex_container", "plotly_chart"]
    assert layer_row_types(at) == ["toggle"]
    assert not key_bodies(at)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_key_follows_the_toggle_with_the_fills_of_the_theme_and_goes_when_it_is_off(
    sample_data_dir, monkeypatch, theme
):
    serve_layer(monkeypatch, "all")
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.context["theme"] = theme
    at.run()
    open_page(at, "map")
    before = (at.get("plotly_chart")[0].proto.spec, layer_card_types(at))

    layer_toggles(at)[0].set_value(True).run()

    assert not at.exception
    assert layer_row_types(at) == ["toggle", "flex_container"]
    assert len(key_bodies(at)) == 4
    levels, outline = key_bodies(at)[:3], key_bodies(at)[3]
    dark = theme == "dark"
    for body, level, text in zip(
        levels,
        gnss_look.LEVELS,
        ["Low: under 2%", "Medium: 2% to under 10%", "High: 10% or more"],
        strict=True,
    ):
        assert f"background:{gnss_look.fill_rgba(level, dark)};" in body
        assert "border:1px solid currentColor" in body
        assert text in body
    assert "Strong outline: 10 aircraft-hours or fewer" in outline
    assert f"color:{gnss_look.look(dark).mark.color}" in outline
    assert "border:" not in outline

    layer_toggles(at)[0].set_value(False).run()

    assert not key_bodies(at)
    assert (at.get("plotly_chart")[0].proto.spec, layer_card_types(at)) == before


def test_the_french_key_and_text_word_the_outline_with_the_real_catalogue(
    sample_data_dir, real_french_catalogue, monkeypatch
):
    serve_layer(monkeypatch, "all")
    at = run_map("fr")

    toggle = layer_toggles(at)[0].set_value(True)
    # The first run left the provider of the app, which reads the session of the
    # script: AppTest formats the options of the select box outside it.
    i18n.set_language_provider(lambda: "fr")
    toggle.run()

    assert "Contour marqué\u00a0: 10 heures-aéronef ou moins" in key_bodies(at)[3]
    legend = next(m.value for m in at.markdown if "contour marqué" in m.value)
    assert (
        "Dans une cellule au contour marqué, une seule heure-aéronef avec une "
        "faible qualité de navigation suffit à la placer au niveau élevé." in legend
    )
    assert not [m for m in at.markdown if "Faible\u00a0:" in m.value]


def open_map_at(query: str) -> AppTest:
    """The Geography page opened by a link with this query string, in a session that has run."""
    return open_address(run_app(), calc_hash("map"), query)


def test_a_link_with_the_layer_opens_the_map_with_the_toggle_and_the_key_on(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")

    at = open_map_at("layer=gnss")

    assert layer_toggles(at)[0].value is True
    assert key_bodies(at)


def test_the_card_of_the_map_has_the_anchor_that_the_link_ends_with(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")

    at = open_map_at("layer=gnss")

    assert [h.proto.anchor for h in at.subheader if h.value.endswith("at a place")] == [
        "points-map"
    ]


def test_the_toggle_writes_and_removes_the_layer_in_the_address_and_keeps_the_other_parameters(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all", "12m")
    at = open_map_at("lang=en&go=1&period=12m")
    keep = {k: at.query_params[k] for k in ("lang", "go", "period")}

    layer_toggles(at)[0].set_value(True).run()

    assert at.query_params["layer"] == "gnss"
    assert {k: at.query_params[k] for k in keep} == keep

    layer_toggles(at)[0].set_value(False).run()

    assert "layer" not in at.query_params
    assert {k: at.query_params[k] for k in keep} == keep


def test_the_address_with_an_unknown_layer_loses_it_when_the_toggle_is_drawn_on_or_off(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")

    at = open_map_at("layer=nothing")

    assert "layer" not in at.query_params

    at = open_map_at("layer=nothing&layer=gnss")

    assert at.query_params["layer"] == "gnss"

    layer_toggles(at)[0].set_value(False).run()

    assert "layer" not in at.query_params


def test_the_toggle_adds_and_removes_only_its_own_name_among_the_layers_of_the_address(
    sample_data_dir, monkeypatch
):
    monkeypatch.setattr(
        layers, "LAYERS", (*layers.LAYERS, layers.Layer("second", "Second layer"))
    )
    serve_layer(monkeypatch, "all")

    at = open_map_at("layer=gnss&layer=second")

    assert at.query_params["layer"] == ["gnss", "second"]

    layer_toggles(at)[0].set_value(False).run()

    assert at.query_params["layer"] == "second"

    layer_toggles(at)[0].set_value(True).run()

    assert at.query_params["layer"] == ["second", "gnss"]


def test_the_address_keeps_the_layer_and_the_page_shows_no_error_when_it_has_no_toggle(
    sample_data_dir, monkeypatch
):
    at = open_map_at("layer=gnss")

    assert not layer_toggles(at)
    assert not at.exception
    assert at.query_params["layer"] == "gnss"


def test_reset_filters_keeps_the_layer_on_and_in_the_address(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all", "12m")
    at = open_map_at("lang=en&go=1&period=12m&layer=gnss")
    assert layer_toggles(at)[0].value is True

    at.sidebar.button(key="reset_filters").click().run()

    assert at.selectbox(key="period").value == "all"
    assert layer_toggles(at)[0].value is True
    assert bool(key_bodies(at))
    assert at.query_params["layer"] == "gnss"


def test_the_legend_and_the_warning_come_after_the_map_and_the_map_keeps_its_place(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")
    at = run_map()
    off = layer_card_types(at)

    layer_toggles(at)[0].set_value(True).run()

    assert layer_card_types(at) == off[:4] + ["markdown", "warning"] + off[4:]


def test_the_warning_gives_the_days_that_the_data_run_reads_again(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "all")
    monkeypatch.setattr(stanford, "RECHECK_DAYS", 5)
    at = run_map()

    layer_toggles(at)[0].set_value(True).run()

    assert at.warning[0].value.startswith(
        "The data of the last 5 days, from 26 November"
    )


def test_the_page_has_no_toggle_and_the_same_map_when_the_shapes_file_is_missing(
    sample_data_dir, monkeypatch, tmp_path, caplog
):
    plain = run_map().get("plotly_chart")[0].proto.spec
    serve_layer(monkeypatch, "all")
    monkeypatch.setattr(gnss_view, "STATIC_DIR", tmp_path)
    st.cache_resource.clear()

    with caplog.at_level(logging.WARNING):
        at = run_map()

    assert not layer_toggles(at)
    assert at.get("plotly_chart")[0].proto.spec == plain
    assert "is not in" in caplog.text


def test_the_page_has_no_toggle_when_the_layer_has_no_row_for_the_selected_period(
    sample_data_dir, monkeypatch
):
    serve_layer(monkeypatch, "30d")

    at = run_map()

    assert at.selectbox(key="period").value == "all"
    assert not layer_toggles(at)


def domain_card(at: AppTest, heading: str):
    """The bordered card of the domain bars with this heading."""
    (card,) = [
        block
        for block in bordered_blocks(at.main)
        if block.children[0].value == heading
    ]
    return card


def domain_card_types(at: AppTest, heading: str) -> list[str]:
    return [child.type for child in domain_card(at, heading).children.values()]


AFTER_LEIDEN = (
    "After August 2023, no source records these domains: "
    "Sabotage, Violence, Information, Espionage."
)
CYBER_NOTE = "Cyber comes from EuRepoC, CEDB, which record only cyber."


def domain_note_of(at: AppTest, heading: str = "Incidents per domain") -> str | None:
    """The note of the Overview domain card, or None when the card has none."""
    card = domain_card(at, heading)
    notes = [c.value for c in card.children.values() if c.type == "markdown"]
    return notes[0] if notes else None


def test_the_overview_domain_card_has_its_note_between_the_chart_and_the_caption(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")
    at = run_app()

    types = domain_card_types(at, "Incidents per domain")
    assert types[-3:] == ["plotly_chart", "markdown", "caption"]
    assert domain_note_of(at) == f"{CYBER_NOTE} {AFTER_LEIDEN}"


def test_the_french_overview_words_the_domain_note_with_the_real_catalogue(
    sample_data_dir, real_french_catalogue, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")
    at = run_app("fr")

    note = domain_note_of(at, "Incidents par domaine")
    assert "incidents cyber" in note
    assert "EuRepoC, CEDB" in note
    assert "Sabotage, Violence, Information, Espionnage" in note
    assert "août 2023" in note


def test_the_french_data_page_dates_the_check_of_the_counted_twice_text(
    sample_data_dir, real_french_catalogue, language, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")
    at = run_app("fr")
    i18n.set_language_provider(lambda: "fr")
    at = open_page(at, "data")
    i18n.set_language_provider(lambda: "en")

    text = " ".join(md.value for md in at.markdown)
    assert "données publiées du 14 décembre 2026" in text
    assert "(3,4\u00a0% à 3,8\u00a0%)" in text


def test_a_period_that_leaves_out_the_end_of_leiden_keeps_the_note(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")
    before = domain_note_of(run_app())
    set_today(monkeypatch, "2026-12-10")
    cedb = read_events("cedb")
    cedb["date"] = "2026-12-01"
    cedb["date_precision"] = "day"
    path = tmp_path / "recent-cedb.parquet"
    frames = [read_all_events(), read_events("eurepoc"), cedb]
    pd.concat(frames, ignore_index=True).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, REVISION, REVISION_DATE))
    st.cache_resource.clear()
    at = run_app()
    at.selectbox(key="period").set_value("30d").run()

    assert domain_note_of(at) == before


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        pytest.param({"sources": ["eodi"]}, None, id="live-air-source-only"),
        pytest.param({"sources": ["leiden"]}, AFTER_LEIDEN, id="leiden-only"),
    ],
)
def test_the_domain_note_follows_the_source_filter(
    sample_data_dir, monkeypatch, tmp_path, filters, expected
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")
    at = run_app()
    for key, value in filters.items():
        at.multiselect(key=key).set_value(value)
    at.run()

    assert domain_note_of(at) == expected
    if expected is None:
        types = domain_card_types(at, "Incidents per domain")
        assert types[-2:] == ["plotly_chart", "caption"]


def test_the_countries_page_domain_card_has_no_note(
    sample_data_dir, monkeypatch, tmp_path
):
    publish_with_sources(monkeypatch, tmp_path, "cedb", "eurepoc")
    at = open_page(run_app(), "countries")

    assert "markdown" not in domain_card_types(at, "Domains")


def test_the_period_control_shows_the_four_labels_of_the_periods(sample_data_dir):
    at = open_page(run_app(), "events")

    assert at.selectbox(key="period").options == [
        "All time",
        "Last 12 months",
        "Last 90 days",
        "Last 30 days",
    ]


@pytest.mark.parametrize(("lang", "mark"), [("en", ""), ("fr", "[fr] ")])
def test_the_limit_on_the_counts_over_time_links_the_coverage_section(
    marked_french_catalogue, language, lang, mark
):
    from app import page_data

    language(lang)

    texts = page_data.count_limits(["eodi", "leiden"])

    assert (
        f"{mark}Counts over time follow the coverage of each source: see "
        f"[{mark}Period covered by each source](#period-covered-by-each-source)."
    ) in texts
    assert not [text for text in texts if "above" in text]
