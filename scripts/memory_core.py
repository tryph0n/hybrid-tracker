"""The logic of `scripts/measure_memory.py` that needs no container and no browser.

It holds the plan of the page loads that fill the cache of the map, and the read of
the memory of a container: the parse of its cgroup files and the sum of the ticket.
"""

import itertools
import re
from dataclasses import dataclass
from urllib.parse import urlencode

from app.filter_query import PERIOD_KEY, SOURCES_KEY
from tracker.addresses import LANGUAGE_PARAM
from tracker.display.i18n import LANGUAGES
from tracker.periods import PERIODS
from tracker.sources import SOURCES

LIMIT_MB = 512
THRESHOLD_MB = 410
MB = 1024 * 1024

DROPPED: tuple[tuple[str, ...], ...] = (
    (),
    ("leiden",),
    ("eurepoc",),
    ("cedb",),
    ("leiden", "eurepoc"),
)
"""The sources that each filter variant leaves out. Each variant changes the points
of the map, so each one is another entry of the cache. EODI is not one: on the
published data, a map without it is the same map (a count of the entries showed it)."""


@dataclass(frozen=True)
class Combination:
    """The inputs of one entry of the cache of the map, with the layer on."""

    period: str
    dark: bool
    language: str
    dropped: tuple[str, ...]

    def query(self) -> str:
        """The query string of the address that opens the page on this entry."""
        pairs = [(PERIOD_KEY, self.period), (LANGUAGE_PARAM, self.language)]
        if self.dropped:
            kept = [code for code in SOURCES if code not in self.dropped]
            pairs.extend((SOURCES_KEY, code) for code in kept)
        return urlencode(pairs)


def session_steps(dark: bool, dropped: tuple[str, ...]) -> list[Combination]:
    """The entries that one session makes, one widget changed from step to step.

    The session opens on the first one, the others follow by the Period selector
    and the language switch. The layer stays on, so the session adds no map with
    the layer off after its first. A theme and a filter variant start a session,
    because a change of either has no simple widget.
    """
    periods = list(PERIODS)
    steps = []
    for index, language in enumerate(LANGUAGES):
        order = periods if index % 2 == 0 else periods[::-1]
        steps.extend(Combination(period, dark, language, dropped) for period in order)
    return steps


def sessions() -> list[list[Combination]]:
    """The sessions of the fill: each theme with each filter variant."""
    return [
        session_steps(dark, dropped)
        for dropped, dark in itertools.product(DROPPED, (False, True))
    ]


def combinations() -> list[Combination]:
    """Every entry of the fill, in the order of the sessions."""
    return list(itertools.chain.from_iterable(sessions()))


def load_plan(count: int) -> list[list[Combination]]:
    """The sessions, played again from the first until `count` steps are made.

    After one pass the cache is full, and each map that a later pass makes
    pushes out another one: the cache holds the 64 last used, the plan has more
    entries than that and plays them in the same order, so a map is pushed out
    before its turn comes again and each step of a later pass misses the cache.
    """
    passes = -(-count // len(combinations()))
    return first_steps(sessions() * passes, count)


def first_steps(
    plan: list[list[Combination]], count: int | None
) -> list[list[Combination]]:
    """Cut the sessions after `count` steps in all, all of them when `count` is None."""
    if count is None:
        return plan
    cut = []
    for steps in plan:
        if count <= 0:
            break
        cut.append(steps[:count])
        count -= len(steps)
    return cut


def session_picks(loads: list[Combination], count: int) -> list[Combination]:
    """Pick `count` loads spread over the list, for the sessions open at once."""
    return [loads[i * len(loads) // count] for i in range(count)]


@dataclass(frozen=True)
class Reading:
    """What one read of the container gives, in the units of the files."""

    current_bytes: int
    peak_bytes: int
    file_mapped_bytes: int
    rss_file_kb: int
    oom_kill: int
    command: str


@dataclass(frozen=True)
class Result:
    """The three terms and their sum, in MB (1024 x 1024 bytes)."""

    current_mb: float
    peak_mb: float
    rss_file_mb: float
    file_mapped_mb: float
    total_mb: float
    oom_kill: int


def parse_report(text: str) -> Reading:
    """Parse the files of the cgroup of the container and of its app process.

    Args:
        text: Each file after a line `==<name>`: memory.current, memory.peak,
            memory.stat, memory.events, status (of process 1) and cmdline.

    Raises:
        ValueError: A file or a field is missing.
    """
    parts = re.split(r"^==(\S+)\n", text, flags=re.MULTILINE)
    files = dict(zip(parts[1::2], parts[2::2], strict=True))

    def field(name: str, pattern: str) -> int:
        match = re.search(pattern, files.get(name, ""), flags=re.MULTILINE)
        if match is None:
            raise ValueError(f"{name}: no {pattern!r} in the report")
        return int(match.group(1))

    return Reading(
        current_bytes=field("memory.current", r"^(\d+)$"),
        peak_bytes=field("memory.peak", r"^(\d+)$"),
        file_mapped_bytes=field("memory.stat", r"^file_mapped (\d+)$"),
        rss_file_kb=field("status", r"^RssFile:\s+(\d+) kB$"),
        oom_kill=field("memory.events", r"^oom_kill (\d+)$"),
        command=files["cmdline"].strip(),
    )


def result_of(reading: Reading) -> Result:
    """The sum of the ticket: peak plus RssFile, less file_mapped, in MB."""
    peak = reading.peak_bytes / MB
    rss_file = reading.rss_file_kb * 1024 / MB
    file_mapped = reading.file_mapped_bytes / MB
    return Result(
        current_mb=reading.current_bytes / MB,
        peak_mb=peak,
        rss_file_mb=rss_file,
        file_mapped_mb=file_mapped,
        total_mb=peak + rss_file - file_mapped,
        oom_kill=reading.oom_kill,
    )


def progress(when: str, result: Result) -> str:
    """The line of a read during a run: it shows if the memory still rises."""
    return (
        f"{when}: memory.current {result.current_mb:.1f}, "
        f"memory.peak {result.peak_mb:.1f}, sum {result.total_mb:.1f} MB"
    )


def report(number: int, result: Result) -> str:
    """The lines of one run: each term, the sum, the threshold and the stop."""
    verdict = "OVER" if result.total_mb > THRESHOLD_MB else "under"
    return (
        f"run {number}: memory.peak {result.peak_mb:.1f} + RssFile "
        f"{result.rss_file_mb:.1f} - file_mapped {result.file_mapped_mb:.1f} = "
        f"{result.total_mb:.1f} MB (MB = 1024 x 1024 bytes, the unit of the "
        f"limit of {LIMIT_MB}; threshold {THRESHOLD_MB}: {verdict}); "
        f"oom_kill {result.oom_kill}, "
        f"{'STOPPED for lack of memory' if result.oom_kill else 'not stopped'}"
    )
