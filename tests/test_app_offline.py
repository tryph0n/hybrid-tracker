"""The dashboard with no network: it starts on the bundled snapshot."""

import json

import pytest
import streamlit as st
from conftest import APP, read_all_events
from streamlit.testing.v1 import AppTest
from test_app import footer_leaves, footer_line, incident_count, open_page

from tracker.display import hub
from tracker.layout import EVENTS_FILE


class RevisionNotFound(Exception):
    """Stands for the Hub answer "Invalid rev id"."""


def refuse_connection(revision):
    raise ConnectionError("no network")


def refuse_revision(revision):
    raise RevisionNotFound("Invalid rev id: " + revision)


SNAPSHOT_REVISION = "64e176b0000000000000000000000000000000aa"


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    """A snapshot folder of the stored events, and the app set to read it."""
    folder = tmp_path / "snapshot"
    folder.mkdir()
    events = read_all_events()
    events.to_parquet(folder / EVENTS_FILE)
    (folder / hub.SNAPSHOT_INFO).write_text(
        json.dumps({"revision": SNAPSHOT_REVISION, "date": "2026-11-20"}),
        encoding="utf-8",
    )
    monkeypatch.setenv(hub.SNAPSHOT_VARIABLE, str(folder))
    st.cache_data.clear()
    st.cache_resource.clear()
    return events


def test_the_app_starts_on_the_snapshot_and_shows_the_notice(snapshot, monkeypatch):
    monkeypatch.setattr(hub, "fetch", refuse_connection)
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    footer = footer_line(at)
    assert "The Hub could not be reached" in footer
    assert "could not be read" not in footer
    assert "snapshot" in footer
    assert f"revision {SNAPSHOT_REVISION[:7]} of 2026-11-20" in footer
    assert footer_leaves(at)[-1].type == "markdown"
    shown = snapshot[snapshot["event_status"] != "dismissed"]
    assert incident_count(at) == len(shown)


def test_an_unknown_revision_says_the_data_could_not_be_read(snapshot, monkeypatch):
    monkeypatch.setenv(hub.REVISION_VARIABLE, "nosuchtag")
    monkeypatch.setattr(hub, "fetch", refuse_revision)
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    footer = footer_line(at)
    assert "The data could not be read at revision nosuchtag" in footer
    assert "could not be reached" not in footer
    assert "snapshot bundled with the app" in footer
    assert f"revision {SNAPSHOT_REVISION[:7]} of 2026-11-20" in footer
    assert footer_leaves(at)[-1].type == "markdown"


def test_the_notice_of_the_snapshot_shows_in_the_footer_of_every_page(
    snapshot, monkeypatch
):
    monkeypatch.setattr(hub, "fetch", refuse_connection)
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    for path in ["map", "events", "about"]:
        at = open_page(at, path)
        assert not at.exception, [error.value for error in at.exception]
        leaf = footer_leaves(at)[-1]
        assert leaf.type == "markdown"
        assert "The Hub could not be reached" in leaf.value
        assert f"revision {SNAPSHOT_REVISION[:7]} of 2026-11-20" in leaf.value
