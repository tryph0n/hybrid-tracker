"""The plotly.js file that the app serves: its name, its write and its clean-up."""

import hashlib
from pathlib import Path

import pytest
from plotly.offline import get_plotlyjs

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


def test_a_stopped_write_leaves_no_file_behind(tmp_path, monkeypatch):
    def stop(self, target):
        raise KeyboardInterrupt

    monkeypatch.setattr(Path, "replace", stop)
    with pytest.raises(KeyboardInterrupt):
        ensure_plotly_js(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_the_files_of_an_earlier_version_go_and_other_files_stay(tmp_path):
    (tmp_path / "plotly-000000000000.min.js").write_text("old")
    other = tmp_path / "NOTICE.txt"
    other.write_text("keep")
    name = ensure_plotly_js(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([name, other.name])
