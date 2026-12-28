"""Measure the memory of the app with the limits of the free host, in a container.

Build the image from the root of the repository (the build is not part of the
measure), then run the script, which does 3 runs and prints the highest sum:

    docker build -t hybrid-tracker-memory:local .
    uv run --group browser python scripts/measure_memory.py --image hybrid-tracker-memory:local

The method, the sum, the duration and the cleanup are in `docs/checks.md`. A step
of the plan is one change of period or language in an open session, not a new page
load: it makes the same map and keeps the layer on, which a new load
turns off. This is a second script and not an option of `scripts/measure_load.py`,
which times a local process: a container with its cgroup is another way to start
the app and another figure.
"""

import argparse
import itertools
import logging
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from measure_load import POLL_SECONDS, PROBE, RUN_TIMEOUT_SECONDS
from memory_core import Combination, Reading, plan, read_memory, sessions
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from app.cache import FIGURE_CACHE_ENTRIES
from app.filter_query import PERIOD_KEY
from app.language import KEY as LANGUAGE_KEY
from app.where import LAYER_KEY
from tracker.display.i18n import LANGUAGES
from tracker.display.pages import MAP_PATH
from tracker.periods import PERIODS

logger = logging.getLogger(__name__)

LIMITS = ["--memory=512m", "--memory-swap=512m", "--cpus=0.1"]
SESSIONS = 5
START_TIMEOUT_SECONDS = 900
LOAD_ATTEMPTS = 3
MOUNT_TIMEOUT_MS = 60_000
RERUN_START_SECONDS = 20
APP_PORT = 8501
CGROUP_ROOT = Path("/sys/fs/cgroup/system.slice")
LOADS = 180
WARM_UP_DONE = "Warm-up done"
SHOWN = """() => {
    for (const gd of document.querySelectorAll('.js-plotly-plot')) {
        const sub = gd._fullLayout && gd._fullLayout.map && gd._fullLayout.map._subplot;
        if (!sub || !sub.map) continue;
        try {
            const ids = sub.map.getStyle().layers.map((x) => x.id);
            return ids.filter((x) => x.startsWith('gnss-') && x.endsWith('-fill')).length >= 2;
        } catch (error) {
            return false;
        }
    }
    return false;
}"""
"""True when the map of the page has the fill layers of both sizes of cell."""


def docker(*args: str, check: bool = True) -> str:
    """Run `docker` with these arguments and return its output, errors included.

    The app writes its log lines to stderr, so `docker logs` needs both.

    Args:
        *args: The arguments of the `docker` command.
        check: Stop when the command fails. Pass False in a cleanup or while
            another error is handled.

    Returns:
        The output of the command, standard error included.

    Raises:
        SystemExit: `check` is true and the command failed; its output is in the
            message.
    """
    done = subprocess.run(
        ["docker", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if check and done.returncode:
        raise SystemExit(f"docker {args[0]} failed: {done.stdout.strip()}")
    return done.stdout


@contextmanager
def container(image: str) -> Iterator[tuple[str, str]]:
    """Start one container of the image with the limits, remove it at the end.

    The name is known before the start, so the container is removed by it also
    when `docker run` fails or the script is interrupted, and no other container
    is touched.

    Yields:
        The name of the container and the address of the app.
    """
    name = f"measure-memory-{uuid.uuid4().hex[:8]}"
    try:
        # The HEALTHCHECK of the Dockerfile would start a second Python process in
        # the measured cgroup (6 to 10 MB); the first measure (#781) used this flag too.
        docker(
            "run", "-d", "--name", name, "--no-healthcheck", *LIMITS,
            "-p", f"127.0.0.1::{APP_PORT}", image,
        )  # fmt: skip
        port = docker("port", name, f"{APP_PORT}/tcp").splitlines()[0].split(":")[-1]
        logger.info("container %s on 127.0.0.1:%s", name, port)
        yield name, f"http://127.0.0.1:{port}"
    finally:
        # A Ctrl-C can reach this process twice, from the terminal and from `uv run`:
        # the second one must not stop the removal.
        stops = (signal.SIGINT, signal.SIGTERM)
        previous = [signal.signal(stop, signal.SIG_IGN) for stop in stops]
        logger.info("docker rm: %s", docker("rm", "-f", name, check=False).strip())
        for stop, handler in zip(stops, previous, strict=True):
            signal.signal(stop, handler)


def wait_ready(name: str, base: str) -> None:
    """Wait until the app answers and its warm-up has ended."""
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(f"{base}/_stcore/health", timeout=2)
        except (urllib.error.URLError, OSError):
            time.sleep(2)
            continue
        if WARM_UP_DONE in docker("logs", name):
            return
        time.sleep(2)
    raise SystemExit(
        f"The app did not finish its warm-up in time:\n{docker('logs', '--tail', '20', name)}"
    )


def state(name: str) -> str:
    """What Docker says about the stop of the container (a memory kill ends it)."""
    return docker(
        "inspect",
        "-f",
        "running={{.State.Running}} OOMKilled={{.State.OOMKilled}} exit={{.State.ExitCode}}",
        name,
        check=False,
    ).strip()


def read_container(name: str) -> Reading:
    """Read the memory of a running container from the host.

    The files are read on the host, not with `docker exec`: a process that
    `docker exec` starts joins the cgroup of the container and would add its own
    pages to the figure. The cgroup of the container is the one that Docker makes
    with the systemd cgroup driver.

    Raises:
        SystemExit: The container is stopped (a kill for lack of memory ends it) or
            its files are not where that driver puts them; the state is in the message.
    """
    ident, pid = docker("inspect", "-f", "{{.Id}} {{.State.Pid}}", name).split()
    try:
        return read_memory(CGROUP_ROOT / f"docker-{ident}.scope", Path("/proc") / pid)
    except (OSError, ValueError) as error:
        raise SystemExit(
            f"Cannot read the container ({state(name)}): {error}"
        ) from error


def open_page(
    browser: Browser, address: str, dark: bool
) -> tuple[BrowserContext, Page]:
    """Open an address in a new context and wait until the app mounts.

    A blank page with `net::ERR_NETWORK_CHANGED` happens at times on this machine
    (Docker networks of another project): the load is tried again, up to
    `LOAD_ATTEMPTS` times.
    """
    for attempt in range(1, LOAD_ATTEMPTS + 1):
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            color_scheme="dark" if dark else "light",
        )
        try:
            page = context.new_page()
            page.goto(address, wait_until="commit")
            page.wait_for_selector('[data-testid="stApp"]', timeout=MOUNT_TIMEOUT_MS)
            return context, page
        except PlaywrightError as error:
            context.close()
            logger.warning(
                "load %d of %d failed, again: %s",
                attempt,
                LOAD_ATTEMPTS,
                str(error).splitlines()[0],
            )
    raise SystemExit(f"The page did not load in {LOAD_ATTEMPTS} attempts: {address}")


def switch_layer_on(page: Page) -> None:
    """Click the toggle of the layer: it is missing when the page offers no layer."""
    toggle = page.locator(f".st-key-{LAYER_KEY} label")
    toggle.wait_for(timeout=MOUNT_TIMEOUT_MS)
    toggle.click()


def wait_idle(pages: list[Page], what: str) -> None:
    """Wait until each page has its script run, with no exception on it.

    `scripts/measure_load.wait_done` waits for the run to be seen, which a page
    that finished while another was waited for never shows again, so the sessions
    that load together need this wait.
    """
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    waiting = list(pages)
    while waiting and time.monotonic() < deadline:
        probes = [(page, page.evaluate(PROBE)) for page in waiting]
        if any(probe["exceptions"] for _, probe in probes):
            raise SystemExit(f"{what}: the page shows an exception")
        waiting = [
            page
            for page, probe in probes
            if probe["state"] != "notRunning" or not probe["containers"]
        ]
        time.sleep(POLL_SECONDS)
    if waiting:
        raise SystemExit(f"{what}: {len(waiting)} page(s) not done in time")


def require_layer(pages: list[Page], what: str) -> None:
    """Wait until each page shows the layer and is done, else stop with an error.

    A run whose pages did not show the layer measured an app without it, so it
    must give no figure.
    """
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    waiting = list(pages)
    while waiting and time.monotonic() < deadline:
        waiting = [page for page in waiting if not page.evaluate(SHOWN)]
        time.sleep(0.5)
    if waiting:
        raise SystemExit(f"{what}: {len(waiting)} page(s) did not show the layer")
    wait_idle(pages, what)


def wait_rerun(page: Page, what: str) -> None:
    """Wait until the page runs its script after a change, then until it is done.

    Raises:
        SystemExit: The page never ran, so the change did not reach the app.
    """
    deadline = time.monotonic() + RERUN_START_SECONDS
    while time.monotonic() < deadline:
        if page.evaluate(PROBE)["state"] == "running":
            break
        time.sleep(POLL_SECONDS)
    else:
        raise SystemExit(f"{what}: the app did not run after the change")
    wait_idle([page], what)


def layer_is_on(page: Page) -> bool:
    """Whether the toggle of the layer is on."""
    return page.locator(f".st-key-{LAYER_KEY} input").is_checked()


def change_to(page: Page, before: Combination, step: Combination) -> None:
    """Change the widget that differs between two steps of a session."""
    if step.language != before.language:
        page.locator(f".st-key-{LANGUAGE_KEY}").get_by_text(
            LANGUAGES[step.language], exact=True
        ).click()
    else:
        page.locator(f".st-key-{PERIOD_KEY}").click()
        page.get_by_role("option").nth(list(PERIODS).index(step.period)).click()
    wait_rerun(page, f"change to {step}")


def fill_session(browser: Browser, base: str, steps: list[Combination]) -> None:
    """Run one session of the fill, with the layer on from its first step."""
    first = steps[0]
    started = time.monotonic()
    context, page = open_page(browser, f"{base}/{MAP_PATH}?{first.query()}", first.dark)
    try:
        wait_idle([page], f"load {first}")
        switch_layer_on(page)
        require_layer([page], f"load {first}")
        logger.info("%.1f s, %s", time.monotonic() - started, first)
        for before, step in itertools.pairwise(steps):
            started = time.monotonic()
            change_to(page, before, step)
            if not layer_is_on(page):
                raise SystemExit(f"{step}: the layer went off after the change")
            require_layer([page], f"step {step}")
            logger.info("%.1f s, %s", time.monotonic() - started, step)
    finally:
        context.close()


@contextmanager
def sessions_open(
    browser: Browser, base: str, picks: list[Combination]
) -> Iterator[None]:
    """Open the sessions together, switch the layer on in each, keep them open."""
    contexts: list[BrowserContext] = []
    try:
        pages = []
        for load in picks:
            context, page = open_page(
                browser, f"{base}/{MAP_PATH}?{load.query()}", load.dark
            )
            contexts.append(context)
            pages.append(page)
        wait_idle(pages, "the sessions")
        for page in pages:
            switch_layer_on(page)
        require_layer(pages, "the sessions")
        logger.info("%d sessions open with the layer on", len(pages))
        yield
    finally:
        for context in contexts:
            context.close()


def one_run(browser: Browser, image: str, number: int, loads: int) -> Reading:
    """One run: a new container, the cache fill, the sessions, the read.

    The memory is printed after each session of the fill, to show if it still
    rises when the cache is full.
    """
    steps = plan(loads)
    with container(image) as (name, base):
        try:
            wait_ready(name, base)
            done = 0
            for session in sessions(steps):
                fill_session(browser, base, session)
                done += len(session)
                reading = read_container(name)
                print(
                    f"run {number}, after {done} steps: {reading.describe()}",
                    flush=True,
                )
            picks = [steps[i * len(steps) // SESSIONS] for i in range(SESSIONS)]
            with sessions_open(browser, base, picks):
                reading = read_container(name)
            print(
                f"run {number}, with {SESSIONS} sessions open: {reading.describe()}",
                flush=True,
            )
            return reading
        except BaseException:
            logger.error("the run failed; the container: %s", state(name))
            raise


def main() -> None:
    """Run the measure `--runs` times and print the highest sum."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True, help="An image that is built")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument(
        "--loads",
        type=int,
        default=LOADS,
        help=f"The number of steps of the fill (under {FIGURE_CACHE_ENTRIES} the "
        f"cache is not full and the figure is not the measure; default {LOADS})",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    if args.loads < FIGURE_CACHE_ENTRIES:
        logger.warning("only %d steps: the figure is not the measure", args.loads)
    readings = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for number in range(1, args.runs + 1):
                readings.append(one_run(browser, args.image, number, args.loads))
        finally:
            browser.close()
    highest = max(readings, key=lambda reading: reading.total)
    print(f"highest of {len(readings)} runs: {highest.describe()}", flush=True)


if __name__ == "__main__":
    main()
