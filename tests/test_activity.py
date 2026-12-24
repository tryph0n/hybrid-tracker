"""The warm-up gives way to a session run: the count of runs in progress."""

import threading
from contextlib import contextmanager

import pytest
from conftest import APP
from streamlit.testing.v1 import AppTest

from app import activity


class Stopped(BaseException):
    """Stands for the exception that Streamlit raises in a script it stops for a rerun."""


def waits_until_idle(timeout: float) -> bool:
    """Whether a thread that calls `wait_until_idle` comes back within the timeout."""
    done = threading.Event()

    def wait():
        activity.wait_until_idle()
        done.set()

    threading.Thread(target=wait, daemon=True).start()
    return done.wait(timeout)


def test_the_wait_returns_at_once_with_no_session_run():
    assert waits_until_idle(10)


def test_the_wait_lasts_while_a_run_is_in_progress_and_ends_with_it():
    with activity.session_run():
        assert not waits_until_idle(0.3)
    assert waits_until_idle(10)


def test_the_wait_lasts_until_the_last_of_two_runs_ends():
    first, second = activity.session_run(), activity.session_run()
    first.__enter__()
    second.__enter__()
    first.__exit__(None, None, None)
    assert not waits_until_idle(0.3)
    second.__exit__(None, None, None)
    assert waits_until_idle(10)


@pytest.mark.parametrize("error", [ValueError, Stopped], ids=["raises", "stopped"])
def test_a_run_that_raises_or_is_stopped_does_not_leave_the_wait_blocked(error):
    with pytest.raises(error), activity.session_run():
        raise error()
    assert waits_until_idle(10)


def test_the_page_script_counts_its_run_from_its_start_to_its_end(
    monkeypatch, sample_data_dir, labels_catalogue, hub_fetches
):
    events = []

    @contextmanager
    def recording_run():
        events.append("start")
        try:
            yield
        finally:
            events.append("end")

    monkeypatch.setattr(activity, "session_run", recording_run)
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.run()
    assert not at.exception
    assert events == ["start", "end"]
