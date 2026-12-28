"""The part of `scripts/measure_memory.py` that needs no container and no browser.

It holds the plan of the loads that fill the cache of the map and the read of the
memory of a container, so that tests can import it without Playwright.
"""

import itertools
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from app.filter_query import PERIOD_KEY, SOURCES_KEY, share_query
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
"""The sources that each filter variant leaves out. Each one changes the points of
the map, so it is another entry of the cache. EODI is not one: on the published
data, a map without it is the same map."""


@dataclass(frozen=True)
class Combination:
    """The inputs of one entry of the cache of the map, with the layer on."""

    period: str
    dark: bool
    language: str
    dropped: tuple[str, ...]

    def query(self) -> str:
        """The query string of the address that opens the page on this entry."""
        kept = [code for code in SOURCES if code not in self.dropped]
        filters = share_query(
            {PERIOD_KEY: self.period, SOURCES_KEY: kept},
            {PERIOD_KEY: "all", SOURCES_KEY: list(SOURCES)},
        )
        return "&".join(
            part
            for part in (filters, urlencode({LANGUAGE_PARAM: self.language}))
            if part
        )


def plan(count: int) -> list[Combination]:
    """The entries to load, `count` of them: the 80 of the plan, played again.

    A session of the plan holds one theme and one filter variant, with each
    period in English and then in French, so that one widget changes from one
    step to the next. The plan has more entries than the cache holds and is played
    in the same order, so after the first pass each step misses the cache.
    """
    periods = list(PERIODS)
    entries = [
        Combination(period, dark, language, dropped)
        for dropped in DROPPED
        for dark in (False, True)
        for index, language in enumerate(LANGUAGES)
        for period in (periods if index % 2 == 0 else periods[::-1])
    ]
    return list(itertools.islice(itertools.cycle(entries), count))


def sessions(loads: list[Combination]) -> list[list[Combination]]:
    """Cut the loads into the sessions that make them: one theme, one filter variant."""
    return [
        list(group)
        for _, group in itertools.groupby(loads, key=lambda c: (c.dark, c.dropped))
    ]


@dataclass(frozen=True)
class Reading:
    """The memory of a container in MB of 1024 x 1024 bytes, the unit of its limit."""

    current: float
    peak: float
    rss_file: float
    file_mapped: float

    @property
    def total(self) -> float:
        """The sum of the ticket: peak plus RssFile, less file_mapped."""
        return self.peak + self.rss_file - self.file_mapped

    def describe(self) -> str:
        """One line with each term, the sum and the side of the threshold."""
        verdict = "OVER" if self.total > THRESHOLD_MB else "under"
        return (
            f"memory.current {self.current:.1f}, memory.peak {self.peak:.1f} + "
            f"RssFile {self.rss_file:.1f} - file_mapped {self.file_mapped:.1f} = "
            f"{self.total:.1f} MB (MB = 1024 x 1024 bytes, the unit of the limit of "
            f"{LIMIT_MB}; threshold {THRESHOLD_MB}: {verdict})"
        )


def read_memory(cgroup: Path, process: Path) -> Reading:
    """Read the memory of a container from the files of its cgroup and of its process 1.

    Args:
        cgroup: The directory of the cgroup of the container.
        process: The `/proc` directory of the app process.

    Raises:
        OSError: A file is missing.
        ValueError: A field is missing in `memory.stat` or `status`.
    """

    def field(path: Path, pattern: str) -> int:
        match = re.search(pattern, path.read_text(), flags=re.MULTILINE)
        if match is None:
            raise ValueError(f"no {pattern!r} in {path}")
        return int(match.group(1))

    return Reading(
        current=int((cgroup / "memory.current").read_text()) / MB,
        peak=int((cgroup / "memory.peak").read_text()) / MB,
        rss_file=field(process / "status", r"^RssFile:\s+(\d+) kB$") * 1024 / MB,
        file_mapped=field(cgroup / "memory.stat", r"^file_mapped (\d+)$") / MB,
    )
