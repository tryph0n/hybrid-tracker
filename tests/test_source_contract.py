"""The contract that each source of the registry keeps."""

import re

import pytest
from conftest import EVENT_SOURCES, recorded_answers, recorded_payloads

from tracker import sources
from tracker.pipeline import ingest
from tracker.store import SEGMENT_RE


@pytest.mark.parametrize("name", sources.SOURCES)
def test_the_key_of_a_source_is_a_lower_case_store_folder_name(name):
    assert name == name.lower()
    assert SEGMENT_RE.fullmatch(name)


@pytest.mark.parametrize("name", sources.SOURCES)
def test_the_key_of_a_source_hides_no_target_and_no_reference(name):
    assert name not in ingest.TARGETS
    assert name not in sources.REFERENCES


@pytest.mark.parametrize("name", sources.SOURCES)
def test_each_source_has_a_kind_that_a_target_selects_and_a_known_table(name):
    source = sources.SOURCES[name]
    assert source.kind in ingest.TARGETS
    assert source.table in ("events", "context")


@pytest.mark.parametrize("name", sources.SOURCES)
def test_the_key_of_an_adapter_is_its_key_in_the_registry(name):
    assert sources.SOURCES[name].adapter.key == name


def test_the_context_tables_are_the_context_sources():
    context = {n for n, s in sources.SOURCES.items() if s.table == "context"}
    assert set(sources.CONTEXT_TABLES) == context


@pytest.mark.parametrize("name", sources.CONTEXT_TABLES)
def test_each_context_source_says_what_its_table_holds(name):
    assert sources.SOURCES[name].adapter.holds.strip()


@pytest.mark.parametrize("name", EVENT_SOURCES)
def test_normalize_works_offline_on_the_recorded_payloads(name):
    events = sources.SOURCES[name].adapter.normalize(recorded_payloads(name))
    ingest.validate(events)
    assert len(events) > 0
    assert set(events["source"]) == {name}
    ids = events["event_id"].astype(str)
    assert list(ids[~ids.str.startswith(f"{name}:")]) == []


@pytest.mark.parametrize("name", EVENT_SOURCES)
def test_the_date_of_the_last_change_is_none_or_a_utc_iso_8601_text(name):
    date = sources.SOURCES[name].adapter.updated_by_source(recorded_payloads(name))
    assert date is None or re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", date)


@pytest.mark.parametrize("name", EVENT_SOURCES)
def test_extract_returns_payloads_of_the_source_that_normalize_reads(name, serve_http):
    serve_http(recorded_answers(name))
    adapter = sources.SOURCES[name].adapter

    payloads = adapter.extract()

    assert {payload.source for payload in payloads} == {name}
    events = adapter.normalize({payload.name: payload.content for payload in payloads})
    assert len(events) > 0
