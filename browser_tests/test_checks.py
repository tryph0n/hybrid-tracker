"""The check of a page fails on each fault, on small apps that have it."""

import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from checks import background_of, check_page

from tracker.paths import ROOT

APPS = Path(__file__).parent / "apps"
pytestmark = pytest.mark.xdist_group("checks")  # one worker: see free_port()

START_TIMEOUT_SECONDS = 60
SHORT_WAIT_MS = 10_000


def free_port() -> int:
    # Binds port 0, closes it, and only then does the caller start the server on
    # it. Another worker could take the port in that window, so all tests of this
    # module run in one worker (`pytestmark`, `--dist loadgroup`).
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(scope="module")
def serve() -> Iterator:
    """Return a function that serves an app of `apps/` and gives its address.

    The apps run from the root of the repository, so the config of the real app
    applies to them (it sets the error banner that the checks look for).
    """
    processes: list[subprocess.Popen[bytes]] = []

    def serve_one(script: str) -> str:
        port = free_port()
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "streamlit",
                    "run",
                    str(APPS / script),
                    "--server.headless=true",
                    "--server.fileWatcherType=none",
                    "--server.address=127.0.0.1",
                    f"--server.port={port}",
                ],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )
        url = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(f"{url}/_stcore/health", timeout=2)
            except OSError:
                time.sleep(0.5)
            else:
                return url
        raise TimeoutError(f"{script} did not start")

    yield serve_one
    for process in processes:
        process.terminate()
    for process in processes:
        process.wait(timeout=20)


def open_app(browser, url):
    context = browser.new_context()
    page = context.new_page()
    page.goto(url)
    return context, page


def test_a_whole_app_passes(browser, serve):
    context, page = open_app(browser, serve("ok_app.py"))
    try:
        check_page(page, "ok", "light", SHORT_WAIT_MS)
    finally:
        context.close()


@pytest.mark.parametrize(
    ("script", "theme", "faults"),
    [
        ("raising_app.py", "light", "1 error banner(s) (stException); no footer links"),
        ("stopped_app.py", "light", "no footer links"),
        ("no_title_app.py", "light", "no title (h1)"),
        (
            "undrawn_chart_app.py",
            "light",
            "1 of 1 chart elements hold no drawn chart",
        ),
        (
            "ok_app.py",
            "dark",
            f"background rgb(255, 255, 255) is not the dark theme ({background_of('dark')})",
        ),
    ],
)
def test_a_fault_fails_the_check_and_names_the_page(
    browser, serve, script, theme, faults
):
    context, page = open_app(browser, serve(script))
    try:
        with pytest.raises(AssertionError) as raised:
            check_page(page, f"the {script} page", theme, SHORT_WAIT_MS)
    finally:
        context.close()

    assert str(raised.value).splitlines()[0] == f"the {script} page: {faults}"
