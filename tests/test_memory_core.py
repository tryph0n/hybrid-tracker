"""scripts/memory_core.py: the sum of the memory and the plan of the loads."""

import itertools

import memory_core
import pytest

REPORT = """==memory.current
419430400
==memory.peak
402653184
==memory.stat
anon 1000
file 2000
file_mapped 10485760
==memory.events
low 0
max 3
oom 1
oom_kill 2
==status
Name:\tstreamlit
RssAnon:\t  200000 kB
RssFile:\t   51200 kB
==cmdline
/app/.venv/bin/python /app/.venv/bin/streamlit run src/start.py \n"""


def test_the_sum_is_peak_plus_rssfile_less_file_mapped_in_mb_of_1024_squared():
    reading = memory_core.parse_report(REPORT)

    result = memory_core.result_of(reading)

    assert (result.peak_mb, result.rss_file_mb, result.file_mapped_mb) == (384, 50, 10)
    assert result.current_mb == 400
    assert result.total_mb == 424
    assert result.oom_kill == 2
    assert "streamlit run" in reading.command


@pytest.mark.parametrize(
    "term",
    [
        "402653184\n",
        "419430400\n",
        "file_mapped 10485760\n",
        "RssFile:\t   51200 kB\n",
        "oom_kill 2\n",
    ],
)
def test_a_report_without_a_term_fails_instead_of_giving_a_sum(term):
    with pytest.raises(ValueError):
        memory_core.parse_report(REPORT.replace(term, ""))


@pytest.mark.parametrize(
    ("oom_kill", "text"),
    [(0, "not stopped"), (1, "STOPPED for lack of memory")],
)
def test_the_report_says_if_the_container_was_stopped(oom_kill, text):
    result = memory_core.Result(290, 300, 40, 5, 335, oom_kill)

    assert text in memory_core.report(1, result)


@pytest.mark.parametrize(("total", "word"), [(410.0, "under"), (410.1, "OVER")])
def test_the_report_compares_the_sum_with_the_threshold_at_its_limit(total, word):
    line = memory_core.report(1, memory_core.Result(0, 0, 0, 0, total, 0))

    assert f"{word}" in line.split("threshold")[1]


def test_the_loads_make_at_least_64_different_entries_of_the_cache():
    keys = {
        (c.period, c.dark, c.language, c.dropped) for c in memory_core.combinations()
    }

    assert len(keys) == len(memory_core.combinations()) >= 64


def test_a_session_changes_one_input_from_one_step_to_the_next():
    for steps in memory_core.sessions():
        for before, step in itertools.pairwise(steps):
            changed = [
                before.period != step.period,
                before.language != step.language,
            ]
            assert changed.count(True) == 1
            assert (before.dark, before.dropped) == (step.dark, step.dropped)


def test_the_address_of_a_load_keeps_the_sources_that_are_not_dropped():
    load = memory_core.Combination("30d", True, "fr", ("leiden", "cedb"))

    assert load.query() == (
        "period=30d&lang=fr&sources=eodi&sources=eurepoc"
        "&sources=stanford&sources=euvsdisinfo"
    )


def test_a_short_run_cuts_the_last_session_and_drops_the_others():
    plan = [["a", "b", "c"], ["d", "e"], ["f"]]

    assert memory_core.first_steps(plan, 4) == [["a", "b", "c"], ["d"]]
    assert memory_core.first_steps(plan, None) == plan


def test_a_long_plan_plays_the_sessions_again_and_misses_a_cache_of_64_each_time():
    plan = memory_core.load_plan(180)
    loads = [step for steps in plan for step in steps]
    cache: dict[memory_core.Combination, None] = {}
    hits = 0
    for load in loads:
        if load in cache:
            hits += 1
            del cache[load]
        cache[load] = None
        if len(cache) > 64:
            del cache[next(iter(cache))]

    assert len(loads) == 180
    assert loads[80:160] == loads[:80]
    assert hits == 0


def test_the_progress_line_gives_the_memory_that_the_cgroup_holds_now():
    line = memory_core.progress(
        "after step 20", memory_core.Result(290, 300, 40, 5, 335, 0)
    )

    assert line == (
        "after step 20: memory.current 290.0, memory.peak 300.0, sum 335.0 MB"
    )
