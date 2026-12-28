"""Measure the memory of the app with the limits of the free host, in a container.

Method (#781, #865): the app image runs in a fresh container with the limits of
the free plan of the host (512 MB, no swap, 0.1 CPU). A headless browser loads the
Geography page with the GNSS layer on for each combination of period, theme,
language and filters, which fills the cache of the map (`FIGURE_CACHE_ENTRIES`
entries), and goes on for 180 loads (two passes and a half of the 80 steps of the
plan), so that the maps of a later pass push out those of the first. Then
`SESSIONS` sessions are open at once with the layer on. A step of the plan is not
a full page load of the ticket: a session opens the page once and then changes one
widget (the period or the language) for each next step, which makes the same map
for the same cost of memory, and keeps the layer on, which a new page load would
turn off. The memory is read from the host (not with `docker exec`, which adds its
own pages to the cgroup) every 20 steps and before the sessions, to show if it
still rises when the cache is full. The result of a run is, in MB of 1024 x 1024 bytes (the unit of the Docker limit):

    memory.peak of the cgroup + RssFile of the app process - file_mapped of memory.stat

The last two terms are the library pages that the host may also count. The result
of the command is the highest of `--runs` runs. Each run starts a new container and
removes it at the end, also after an error. The command touches no other container,
network or image.

Build the image first, from the root of the repository (the build is not part of
the measure):

    docker build -t hybrid-tracker-memory:local .

Then run (one command, three runs, about 2 hours: see `docs/checks.md`):

    uv run --group browser python scripts/measure_memory.py --image hybrid-tracker-memory:local

The script reuses the page probe and the wait of `scripts/measure_load.py`, which
measures times of a local process: a container with its cgroup is another way to
start the app and another figure, so it is a second script and not an option.
"""

import argparse
import itertools
import json
import logging
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from measure_load import POLL_SECONDS, PROBE, RUN_TIMEOUT_SECONDS
from memory_core import (
    Combination,
    Result,
    load_plan,
    parse_report,
    progress,
    report,
    result_of,
    session_picks,
)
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

LIMITS = ["--memory=512m", "--memory-swap=512m"]
SESSIONS = 5
CPUS = "0.1"
START_TIMEOUT_SECONDS = 900
LOAD_ATTEMPTS = 3
MOUNT_TIMEOUT_MS = 60_000
RERUN_START_SECONDS = 20
LABEL = "hybrid-tracker-memory-measure"
APP_PORT = 8501
CGROUP_ROOT = Path("/sys/fs/cgroup/system.slice")
PROGRESS_EVERY = 20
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
    """Run `docker` with these arguments and return its output."""
    done = subprocess.run(
        ["docker", *args], capture_output=True, text=True, check=check
    )
    return done.stdout


@contextmanager
def container(image: str, cpus: str) -> Iterator[tuple[str, str]]:
    """Start one container of the image with the limits, remove it at the end.

    The container gets a free port of 127.0.0.1 from Docker and a label, and is
    removed by its id, so no other container is touched.

    Yields:
        The id of the container and the address of the app.
    """
    name = f"measure-memory-{uuid.uuid4().hex[:8]}"
    ident = docker(
        "run",
        "-d",
        "--name",
        name,
        "--label",
        LABEL,
        *LIMITS,
        f"--cpus={cpus}",
        "-p",
        f"127.0.0.1::{APP_PORT}",
        image,
    ).strip()
    try:
        port = docker("port", ident, f"{APP_PORT}/tcp").split(":")[-1].strip()
        logger.info("container %s (%s) on 127.0.0.1:%s", name, ident[:12], port)
        yield ident, f"http://127.0.0.1:{port}"
    finally:
        docker("rm", "-f", ident, check=False)
        logger.info("container %s removed", name)


def logs(ident: str, *options: str) -> str:
    """The log of the container: the app writes its lines to stderr."""
    done = subprocess.run(
        ["docker", "logs", *options, ident],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout + done.stderr


def wait_ready(ident: str, base: str) -> None:
    """Wait until the app answers and its warm-up has ended."""
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(f"{base}/_stcore/health", timeout=2)
        except (urllib.error.URLError, OSError):
            time.sleep(2)
            continue
        if WARM_UP_DONE in logs(ident):
            return
        time.sleep(2)
    raise SystemExit(f"The app did not finish its warm-up in time:\n{logs_tail(ident)}")


def logs_tail(ident: str) -> str:
    """The last lines of the log of the container."""
    return "\n".join(logs(ident, "--tail", "20").splitlines())


def stopped_state(ident: str) -> str:
    """What Docker says about the stop of the container, for the report."""
    return docker(
        "inspect",
        "-f",
        "running={{.State.Running}} OOMKilled={{.State.OOMKilled}} "
        "exit={{.State.ExitCode}}",
        ident,
        check=False,
    ).strip()


def read_container(ident: str) -> Result:
    """Read the cgroup and the app process of a running container from the host.

    The files are read on the host, not with `docker exec`: a process that
    `docker exec` starts joins the cgroup of the container and would add its own
    pages to the figure.

    Raises:
        SystemExit: The container is not running (it may have been stopped for
            lack of memory) or its files are not where Docker with the systemd
            cgroup driver puts them; the state that Docker gives is in the message.
    """
    state = docker("inspect", "-f", "{{.Id}} {{.State.Pid}}", ident, check=False)
    full_id, _, pid = state.strip().partition(" ")
    cgroup = CGROUP_ROOT / f"docker-{full_id}.scope"
    process = Path("/proc") / pid
    names = ["memory.current", "memory.peak", "memory.stat", "memory.events"]
    try:
        text = "".join(f"=={name}\n{(cgroup / name).read_text()}" for name in names)
        text += f"==status\n{(process / 'status').read_text()}"
        text += f"==cmdline\n{(process / 'cmdline').read_text().replace(chr(0), ' ')}\n"
    except OSError as error:
        raise SystemExit(
            f"Cannot read the container ({stopped_state(ident)}): {error}"
        ) from error
    reading = parse_report(text)
    if "streamlit" not in reading.command:
        raise SystemExit(f"Process 1 is not the app: {reading.command!r}")
    return result_of(reading)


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


def layer_shown(page: Page) -> bool:
    """Whether the map of the page has the layer of both sizes of cell."""
    return bool(page.evaluate(SHOWN))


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
        waiting = [page for page in waiting if not layer_shown(page)]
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


def fill_session(
    browser: Browser,
    base: str,
    steps: list[Combination],
    done: int,
    total: int,
    after_step: Callable[[int], None],
) -> int:
    """Run one session of the fill, with the layer on from its first step.

    Returns:
        The number of steps done in all, after this session.
    """
    first = steps[0]
    started = time.monotonic()
    context, page = open_page(browser, f"{base}/{MAP_PATH}?{first.query()}", first.dark)
    try:
        wait_idle([page], f"load {first}")
        switch_layer_on(page)
        require_layer([page], f"load {first}")
        done += 1
        logger.info(
            "fill %d of %d: %.1f s, %s", done, total, time.monotonic() - started, first
        )
        after_step(done)
        for before, step in itertools.pairwise(steps):
            started = time.monotonic()
            change_to(page, before, step)
            if not layer_is_on(page):
                raise SystemExit(f"{step}: the layer went off after the change")
            require_layer([page], f"step {step}")
            done += 1
            logger.info(
                "fill %d of %d: %.1f s, %s",
                done,
                total,
                time.monotonic() - started,
                step,
            )
            after_step(done)
        return done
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


def store(path: Path | None, record: dict[str, object]) -> None:
    """Append one record to the results file as a line of JSON, when there is one."""
    if path:
        with path.open("a") as sink:
            sink.write(json.dumps(record) + "\n")


def one_run(
    browser: Browser,
    image: str,
    plan: list[list[Combination]],
    number: int,
    results: Path | None,
) -> Result:
    """One run: a new container, the cache fill, the sessions, the read.

    Every `PROGRESS_EVERY` steps and before the sessions, the memory is read,
    printed and stored, to show if it still rises when the cache is full.
    """

    def note(when: str, ident: str) -> None:
        result = read_container(ident)
        print(progress(when, result), flush=True)
        store(results, {"run": number, "when": when, **asdict(result)})

    with container(image, CPUS) as (ident, base):
        try:
            wait_ready(ident, base)
            total = sum(len(steps) for steps in plan)
            done = 0

            def after_step(done: int) -> None:
                if done % PROGRESS_EVERY == 0:
                    note(f"run {number}, after step {done}", ident)

            for steps in plan:
                done = fill_session(browser, base, steps, done, total, after_step)
            note(f"run {number}, before the sessions", ident)
            with sessions_open(
                browser,
                base,
                session_picks([c for steps in plan for c in steps], SESSIONS),
            ):
                return read_container(ident)
        except BaseException:
            logger.error("the run failed; the container: %s", stopped_state(ident))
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
        help="The number of page loads of the fill (a short proof is not a measure "
        f"under {FIGURE_CACHE_ENTRIES}; the default is {LOADS})",
    )
    parser.add_argument(
        "--results", type=Path, help="Append each result here as a line of JSON"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    plan = load_plan(args.loads)
    steps = sum(len(session) for session in plan)
    if steps < FIGURE_CACHE_ENTRIES:
        logger.warning(
            "only %d steps: the cache is not full, the figure is not the measure",
            steps,
        )
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for number in range(1, args.runs + 1):
                result = one_run(browser, args.image, plan, number, args.results)
                results.append(result)
                print(report(number, result), flush=True)
                store(args.results, {"run": number, "when": "final", **asdict(result)})
        finally:
            browser.close()
    highest = max(results, key=lambda result: result.total_mb)
    print(f"highest of {len(results)} runs: {highest.total_mb:.1f} MB", flush=True)


if __name__ == "__main__":
    main()
