"""scripts/memory_core.py: the sum of the memory and the plan of the loads."""

import itertools

import memory_core
import pytest

from app.cache import FIGURE_CACHE_ENTRIES


def test_the_sum_is_peak_plus_rssfile_less_file_mapped_in_mb_of_1024_squared(tmp_path):
    (tmp_path / "memory.current").write_text("419430400\n")
    (tmp_path / "memory.peak").write_text("402653184\n")
    (tmp_path / "memory.stat").write_text("anon 1000\nfile_mapped 10485760\n")
    (tmp_path / "status").write_text("Name:\tstreamlit\nRssFile:\t   51200 kB\n")

    reading = memory_core.read_memory(tmp_path, tmp_path)

    assert (reading.current, reading.peak, reading.rss_file, reading.file_mapped) == (
        400,
        384,
        50,
        10,
    )
    assert reading.total == 424


@pytest.mark.parametrize(("total", "word"), [(410.0, "under"), (410.1, "OVER")])
def test_the_line_compares_the_sum_with_the_threshold_at_its_limit(total, word):
    line = memory_core.Reading(0, total, 0, 0).describe()

    assert line.endswith(f"{word})")


def test_a_session_changes_one_input_from_one_step_to_the_next():
    for steps in memory_core.sessions(memory_core.plan(180)):
        for before, step in itertools.pairwise(steps):
            changed = [before.period != step.period, before.language != step.language]
            assert changed.count(True) == 1
            assert (before.dark, before.dropped) == (step.dark, step.dropped)


def test_a_long_plan_misses_a_full_cache_on_each_step_after_the_first_pass():
    loads = memory_core.plan(180)
    cache: dict[memory_core.Combination, None] = {}
    hits = 0
    for load in loads:
        if load in cache:
            hits += 1
            del cache[load]
        cache[load] = None
        if len(cache) > FIGURE_CACHE_ENTRIES:
            del cache[next(iter(cache))]

    assert len(loads) == 180
    assert len(set(loads)) > FIGURE_CACHE_ENTRIES
    assert hits == 0
