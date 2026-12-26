"""Measure the load and interaction times of the dashboard in a limited process.

Method (the same for each change, so the numbers compare): the app runs in one
local process limited to 10% of one CPU, which emulates the free host. A new
browser context (headless Chromium, 1366 x 900) serves each run. A page is done
when `data-test-script-state` of the app goes from `running` to `notRunning` and
at least one element container exists. The charts are drawn at the last change of
the number of drawn charts, once that number has not changed for 4 s. A page that
has no chart element once it is done (Incidents, Credits, About) is done on the done
marker alone, after the same 4 s, and has no charts-drawn measure. A drawn
chart is a chart element that holds a Plotly chart with its SVG, as the browser
tests count it (the probe of `browser_tests/probe.py`, which this script loads
from its own checkout).

Playwright comes from the locked `browser` group, so the browser tests and this
script use one Playwright version and one browser build. Install the browser
once, then run:

    uv run --group browser playwright install chromium
    uv run --group browser python scripts/measure_load.py --runs 5

Use `--root` to measure another checkout (for example the base commit).

To measure an app that already runs (for example the live host), give its
address: nothing starts locally and no CPU limit applies. `--pages` lists the
address paths to measure (the empty string is the Overview, the default page).
A page with filters gets the page done, the repeat visit and the Period change;
Data, Credits and About get the page done and the repeat visit only. Each
measure is named with its page. Wake a free service with one visit first, and
never schedule this run. ADDRESS is the app address, for example
https://hybrid-tracker.onrender.com:

    uv run --group browser python scripts/measure_load.py --url ADDRESS --runs 5
    uv run --group browser python scripts/measure_load.py --url ADDRESS --pages "" map countries actors events data credits about
"""

import argparse
import importlib.util
import logging
import os
import shutil
import socket
import statistics
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Page, sync_playwright

from app.navigation import uses_filters
from tracker.paths import ROOT

logger = logging.getLogger(__name__)

CHART_QUIET_SECONDS = 4
START_TIMEOUT_SECONDS = 180
RUN_TIMEOUT_SECONDS = 180
POLL_SECONDS = 0.05
PERIOD_AFTER = "Last 12 months"


def load_probe() -> str:
    """Return the page probe of the browser tests, read from this checkout."""
    path = ROOT / "browser_tests" / "probe.py"
    spec = importlib.util.spec_from_file_location("page_probe", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"Cannot load the page probe from {path}.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PROBE


PROBE = load_probe()


def port_answers(port: int) -> bool:
    """Whether something listens on the local port."""
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def start_server(
    root: Path, port: int, quota: str, hf_home: str, entry: str, ready_text: str
) -> subprocess.Popen:
    """Start the app in a CPU-limited scope and wait until it answers.

    When `ready_text` is not empty, also wait until the server log has it (the
    end of the warm-up), so that the session starts after it.
    """
    if port_answers(port):
        raise SystemExit(f"Port {port} is taken: stop that server first.")
    command = [
        "uv",
        "run",
        "--no-dev",
        "streamlit",
        "run",
        entry,
        "--server.headless=true",
        "--server.fileWatcherType=none",
        "--server.address=127.0.0.1",
        f"--server.port={port}",
    ]
    if quota:
        command = [
            "systemd-run",
            "--user",
            "--scope",
            "--quiet",
            "-p",
            f"CPUQuota={quota}",
            *command,
        ]
    log = Path(hf_home) / "server.log"
    with log.open("wb") as sink:
        process = subprocess.Popen(
            command,
            cwd=root,
            env={**os.environ, "HF_HOME": hf_home},
            stdout=sink,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=2)
        except (urllib.error.URLError, OSError):
            time.sleep(1)
            continue
        if not ready_text or ready_text in log.read_text(errors="replace"):
            return process
        time.sleep(1)
    stop_server(process)
    raise SystemExit("The app did not start in time.")


def stop_server(process: subprocess.Popen) -> None:
    """Stop the app and the processes it started."""
    try:
        os.killpg(process.pid, 15)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, 9)
        process.wait()


def wait_done(page: Page, started: float) -> tuple[float, float | None]:
    """Seconds from `started` to the page done and to the charts drawn.

    The second value is `None` for a page with no chart element: no chart is
    coming when the page is done and none exists for `CHART_QUIET_SECONDS`.

    Raises:
        TimeoutError: The page is not done within `RUN_TIMEOUT_SECONDS`.
    """
    seen_running = False
    done = None
    done_at = started
    charts = 0
    charts_changed = started
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        probe = page.evaluate(PROBE)
        now = time.monotonic()
        if probe["state"] == "running":
            seen_running = True
        elif (
            probe["state"] == "notRunning"
            and seen_running
            and probe["containers"] > 0
            and done is None
        ):
            done = now - started
            done_at = now
        if probe["drawn"] != charts:
            charts = probe["drawn"]
            charts_changed = now
        if (
            done is not None
            and charts > 0
            and now - charts_changed >= CHART_QUIET_SECONDS
        ):
            return done, charts_changed - started
        if (
            done is not None
            and probe["charts"] == 0
            and now - done_at >= CHART_QUIET_SECONDS
        ):
            return done, None
        time.sleep(POLL_SECONDS)
    raise TimeoutError("The page was not done in time.")


def page_url(base: str, path: str) -> str:
    """Return the address of the page with this address path under `base`."""
    return f"{base.rstrip('/')}/{path}" if path else base.rstrip("/")


def page_name(path: str) -> str:
    """Return the name of a page in the output: its path, `overview` when empty."""
    return path or "overview"


def change_period(page: Page) -> float:
    """Select another Period and return the seconds until the page is done."""
    page.locator('[data-testid="stSelectbox"]').filter(has_text="Period").click()
    started = time.monotonic()
    page.get_by_role("option", name=PERIOD_AFTER).click()
    return wait_done(page, started)[0]


def one_run(
    browser, url: str, first_load_only: bool, with_period: bool = True
) -> dict[str, float]:
    """One new browser context: a load, a repeat visit and a Period change.

    The Period change is left out when `with_period` is false (a page with no
    filter).
    """
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    try:
        page = context.new_page()
        started = time.monotonic()
        page.goto(url)
        done, charts = wait_done(page, started)
        times = {"load": done}
        if charts is not None:
            times["load_charts"] = charts
        if first_load_only:
            return times
        started = time.monotonic()
        page.reload()
        times["repeat"], charts = wait_done(page, started)
        if charts is not None:
            times["repeat_charts"] = charts
        if with_period:
            times["period"] = change_period(page)
        return times
    finally:
        context.close()


def check_download(browser, url: str) -> None:
    """Log the CSV requests of a load, then click the download and watch the runs."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    try:
        page = context.new_page()
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        started = time.monotonic()
        page.goto(url)
        wait_done(page, started)
        media = [a for a in requests if urlparse(a).path.startswith("/media/")]
        logger.info("media requests during the load: %s", media)
        with page.expect_download() as download:
            page.get_by_test_id("stDownloadButton").locator("button").click()
        text = Path(download.value.path()).read_text(encoding="utf-8")
        logger.info(
            "downloaded %s, %s lines",
            download.value.suggested_filename,
            len(text.splitlines()),
        )
        states = set()
        end = time.monotonic() + 3
        while time.monotonic() < end:
            states.add(page.evaluate(PROBE)["state"])
            time.sleep(POLL_SECONDS)
        logger.info("script states within 3 s after the click: %s", sorted(states))
    finally:
        context.close()


def summary(values: list[float]) -> str:
    """Median and range of the runs, in seconds."""
    return f"{statistics.median(values):.1f} s ({min(values):.1f} to {max(values):.1f})"


def measure_pages(
    browser,
    base: str,
    args: argparse.Namespace,
    results: dict[str, list[float]],
    warm_up: bool,
) -> None:
    """Measure each page of `args.pages` and add the times to `results`.

    A measure is named with its page when `--url` or `--pages` is given, so the
    names of the default run stay as they were. A page with no filter has no
    Period change. `warm_up` makes one run per page that is not kept.
    """
    named = bool(args.url or args.pages != [""])
    for path in args.pages:
        address = page_url(base, path)
        with_period = uses_filters(path)
        if warm_up:
            one_run(browser, address, False, with_period)
        for _ in range(args.runs):
            for name, value in one_run(browser, address, False, with_period).items():
                key = f"{page_name(path)} {name}" if named else name
                results.setdefault(key, []).append(value)


def main() -> None:
    """Run the scenarios and print the median and the range of each measure."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument(
        "--entry",
        default="src/start.py",
        help="Script to run, relative to the root (the base commit has only "
        "src/streamlit_app.py)",
    )
    parser.add_argument(
        "--ready-text",
        default="",
        help="Log text to wait for before a session starts (the end of the warm-up)",
    )
    parser.add_argument("--port", type=int, default=8601)
    parser.add_argument(
        "--url",
        help="Address of an app that already runs: nothing starts locally, no "
        "CPU limit applies, and no warm-up run is made",
    )
    parser.add_argument(
        "--pages",
        nargs="+",
        default=[""],
        metavar="PATH",
        help='Address paths to measure, "" is the Overview (default: "" only)',
    )
    parser.add_argument("--quota", default="10%", help="CPUQuota, empty for none")
    parser.add_argument(
        "--first-session",
        action="store_true",
        help="Measure the first load after a start, with an empty HF_HOME",
    )
    parser.add_argument(
        "--check-download",
        action="store_true",
        help="Instead of the times: check the CSV requests and the download click",
    )
    args = parser.parse_args()
    if args.url and (args.first_session or args.check_download):
        parser.error("--url cannot go with --first-session or --check-download")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    url = args.url or f"http://127.0.0.1:{args.port}"
    results: dict[str, list[float]] = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            if args.check_download:
                home = tempfile.mkdtemp(prefix="hf-home-")
                server = start_server(
                    args.root,
                    args.port,
                    args.quota,
                    home,
                    args.entry,
                    args.ready_text,
                )
                try:
                    check_download(browser, url)
                finally:
                    stop_server(server)
                    shutil.rmtree(home, ignore_errors=True)
            elif args.first_session:
                for _ in range(args.runs):
                    home = tempfile.mkdtemp(prefix="hf-home-")
                    server = start_server(
                        args.root,
                        args.port,
                        args.quota,
                        home,
                        args.entry,
                        args.ready_text,
                    )
                    try:
                        for name, value in one_run(browser, url, True).items():
                            results.setdefault(name, []).append(value)
                    finally:
                        stop_server(server)
                        shutil.rmtree(home, ignore_errors=True)
            elif args.url:
                measure_pages(browser, url, args, results, warm_up=False)
            else:
                home = tempfile.mkdtemp(prefix="hf-home-")
                server = start_server(
                    args.root,
                    args.port,
                    args.quota,
                    home,
                    args.entry,
                    args.ready_text,
                )
                try:
                    measure_pages(browser, url, args, results, warm_up=True)
                finally:
                    stop_server(server)
                    shutil.rmtree(home, ignore_errors=True)
        finally:
            browser.close()
    for name, values in results.items():
        logger.info(
            "%s: %s, runs %s", name, summary(values), [round(v, 1) for v in values]
        )


if __name__ == "__main__":
    main()
