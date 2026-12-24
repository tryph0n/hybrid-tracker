"""Tell the warm-up thread when a session run is in progress, so a visitor gets the CPU first."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager

_changed = threading.Condition()
_runs = 0


@contextmanager
def session_run() -> Iterator[None]:
    """Count one session run in progress, from its start to its end.

    The count goes down in a `finally`, so a run that raises, or that Streamlit
    stops for a rerun (an exception too), never leaves the warm-up waiting.
    """
    global _runs
    with _changed:
        _runs += 1
    try:
        yield
    finally:
        with _changed:
            _runs -= 1
            _changed.notify_all()


def wait_until_idle() -> None:
    """Block the calling thread while a session run is in progress.

    The warm-up calls it between two steps, never inside one: a session that
    needs the value of a step in progress waits for it on the lock of the cache.
    """
    with _changed:
        _changed.wait_for(lambda: _runs == 0)
