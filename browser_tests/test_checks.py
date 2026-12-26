"""The check of a page fails on each fault, on small apps that have it."""

import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from checks import (
    Surroundings,
    axe_faults,
    axe_faults_of,
    background_of,
    check_page,
)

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
            "cut_text_app.py",
            "light",
            (
                'text cut in a tile or a link: "A label with too many words", '
                '"the base period of the change", "A link with too many words"'
            ),
        ),
        (
            "covered_text_app.py",
            "light",
            (
                'text under a button bar: "An entry of a legend", '
                '"A text above a table that is not as wide as the text"; '
                "icon of a chart button at 1.61:1"
            ),
        ),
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


def test_a_missing_text_alternative_fails_the_check_and_names_rule_and_element(
    browser, serve
):
    context, page = open_app(browser, serve("image_without_text_app.py"))
    try:
        with pytest.raises(AssertionError) as raised:
            check_page(page, "the image page", "light", SHORT_WAIT_MS)
    finally:
        context.close()

    assert re.fullmatch(
        r"the image page: axe image-alt on 1 element\(s\): .*\bimg\b.*",
        str(raised.value).splitlines()[0],
    )


def node(ratio: float | None = None, target: str = "p") -> dict:
    checks = [] if ratio is None else [{"data": {"contrastRatio": ratio}}]
    return {"target": [target], "any": checks}


@pytest.mark.parametrize(
    ("rule", "ratio", "theme", "around", "kept"),
    [
        pytest.param(
            "color-contrast",
            3.5,
            "dark",
            Surroundings(False, True),
            False,
            id="segment-at-limit",
        ),
        pytest.param(
            "color-contrast",
            3.49,
            "dark",
            Surroundings(False, True),
            True,
            id="segment-under-limit",
        ),
        pytest.param(
            "color-contrast",
            None,
            "dark",
            Surroundings(False, True),
            True,
            id="segment-no-ratio",
        ),
        pytest.param(
            "color-contrast",
            3.9,
            "light",
            Surroundings(False, True),
            True,
            id="segment-light",
        ),
        pytest.param(
            "color-contrast",
            3.9,
            "dark",
            Surroundings(False, False),
            True,
            id="enabled-widget",
        ),
        pytest.param(
            "color-contrast",
            2.37,
            "light",
            Surroundings(True, False),
            False,
            id="disabled-widget",
        ),
        pytest.param(
            "image-alt", None, "dark", Surroundings(True, True), True, id="other-rule"
        ),
    ],
)
def test_the_scan_leaves_out_only_the_two_kinds_of_nodes(
    rule, ratio, theme, around, kept
):
    violations = [{"id": rule, "nodes": [node(ratio)]}]
    faults = axe_faults_of(violations, theme, {json.dumps(["p"]): around})

    assert bool(faults) is kept
    if kept:
        assert faults == [f"axe {rule} on 1 element(s): p"]


def test_a_node_with_no_reading_of_its_surroundings_is_kept():
    violations = [{"id": "color-contrast", "nodes": [node(3.9, "span")]}]

    assert axe_faults_of(violations, "dark", {}) == [
        "axe color-contrast on 1 element(s): span"
    ]


LOW_CONTRAST = "color:#888;background:#fff"
"""3.54:1, above the 3.5:1 of a selected segment and under the 4.5:1 of the rule."""

NODES_PAGE = f"""<style>body {{ background:#fff }} p, button {{ {LOW_CONTRAST} }}</style>
<div data-testid="stElementContainer"><input disabled><p id="disabled">some text</p></div>
<div data-testid="stElementContainer"><input><p id="enabled">some text</p></div>
<p id="outside">some text</p>
<div class="st-key-language">
  <button data-selected="true"><p id="selected">some text</p></button>
  <button data-selected="false"><p id="unselected">some text</p></button>
</div>
<div class="st-key-where"><button data-selected="true"><p id="place">some text</p></button></div>
<div class="st-key-other"><button data-selected="true"><p id="other">some text</p></button></div>"""

BELOW_THE_FOLD_PAGE = """<div style="height:100vh;overflow:hidden">
  <div data-testid="stMain" style="height:100vh;overflow:auto">
    <div style="height:3000px"></div><p id="low" style="color:#bbb;background:#fff">some text</p>
  </div>
</div>"""


@pytest.mark.parametrize(
    ("html", "faults"),
    [
        pytest.param(
            NODES_PAGE,
            [
                "axe color-contrast on 4 element(s): #enabled, #outside, #unselected and 1 more"
            ],
            id="page-reading-of-the-nodes",
        ),
        pytest.param(
            BELOW_THE_FOLD_PAGE,
            ["axe color-contrast on 1 element(s): #low"],
            id="text-below-the-first-screen",
        ),
    ],
)
def test_the_scan_reads_the_page_around_each_node_and_the_whole_page(
    browser, html, faults
):
    context = browser.new_context()
    try:
        page = context.new_page()
        page.set_content(html)
        found = axe_faults(page, "dark")
        assert [f for f in found if f.startswith("axe color-contrast")] == faults
    finally:
        context.close()
