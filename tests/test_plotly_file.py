"""The plotly.js file that the app serves: its name, its write and its clean-up."""

import hashlib
import os
import time
from fnmatch import fnmatch

import pytest
from conftest import ROOT
from plotly.offline import get_plotlyjs

from tracker.display import plotly_file
from tracker.display.plotly_file import ensure_plotly_js, plotly_js_name


def test_the_name_holds_the_hash_of_the_script_of_the_installed_package():
    digest = hashlib.sha256(get_plotlyjs().encode("utf-8")).hexdigest()[:12]
    assert plotly_js_name() == f"plotly-{digest}.min.js"


def test_the_file_is_the_script_of_the_installed_package(tmp_path):
    name = ensure_plotly_js(tmp_path)
    assert name == plotly_js_name()
    assert (tmp_path / name).read_bytes() == get_plotlyjs().encode("utf-8")
    assert [p.name for p in tmp_path.iterdir()] == [name]


def test_a_second_call_writes_nothing_so_a_read_only_folder_works(tmp_path):
    name = ensure_plotly_js(tmp_path)
    tmp_path.chmod(0o555)
    try:
        assert ensure_plotly_js(tmp_path) == name
    finally:
        tmp_path.chmod(0o755)


def test_a_missing_file_in_a_read_only_folder_fails_loudly(tmp_path):
    if os.geteuid() == 0:
        pytest.skip("root writes in a read-only folder")
    tmp_path.chmod(0o555)
    try:
        with pytest.raises(OSError):
            ensure_plotly_js(tmp_path)
    finally:
        tmp_path.chmod(0o755)


def test_a_stopped_write_leaves_no_half_file_under_the_final_name(
    tmp_path, monkeypatch
):
    def stop(source, target):
        raise KeyboardInterrupt

    monkeypatch.setattr(plotly_file.os, "replace", stop)
    with pytest.raises(KeyboardInterrupt):
        ensure_plotly_js(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_the_files_of_an_earlier_version_and_old_temporary_files_go(tmp_path):
    old = tmp_path / "plotly-000000000000.min.js"
    old.write_text("old")
    stale = tmp_path / "plotly-111111111111.min.js.abc.tmp"
    stale.write_text("half")
    expired = time.time() - plotly_file.TEMP_MAX_AGE - 10
    os.utime(stale, (expired, expired))
    running = tmp_path / "plotly-222222222222.min.js.def.tmp"
    running.write_text("half")
    other = tmp_path / "NOTICE.txt"
    other.write_text("keep")
    name = ensure_plotly_js(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        [name, running.name, other.name]
    )


def test_two_writes_at_the_same_time_end_with_one_complete_file(tmp_path, monkeypatch):
    real_replace = os.replace

    def second_process_first(source, target):
        monkeypatch.setattr(plotly_file.os, "replace", real_replace)
        ensure_plotly_js(tmp_path)
        real_replace(source, target)

    monkeypatch.setattr(plotly_file.os, "replace", second_process_first)
    name = ensure_plotly_js(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == get_plotlyjs().encode("utf-8")


@pytest.mark.parametrize("ignore_file", [".gitignore", ".dockerignore"])
def test_git_and_docker_leave_the_generated_file_out(ignore_file):
    lines = (ROOT / ignore_file).read_text().splitlines()
    patterns = [line for line in lines if "plotly" in line]
    assert any(fnmatch(f"src/static/{plotly_js_name()}", p) for p in patterns)
