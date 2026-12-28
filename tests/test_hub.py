"""The loader of the published tables: Hub read, snapshot fallback, revision."""

import ast
import datetime
import json
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import create_autospec

import pandas as pd
import pytest
from conftest import ROOT

from tracker import gnss_cells
from tracker.display import charts, gnss_coarse, hub
from tracker.errors import UserError
from tracker.layout import EVENTS_FILE

pytestmark = pytest.mark.disable_socket

SHA = "4a22c978a3094102a3487dab5cdbdb4c52d6600d"


class FakeCommitsApi:
    """Stand-in for `HfApi.list_repo_commits`: one commit, and a log of calls."""

    def __init__(self) -> None:
        self.listed: list[tuple] = []

    def list_repo_commits(self, repo_id, repo_type, revision):
        self.listed.append((repo_id, repo_type, revision))
        when = datetime.datetime(2026, 11, 26, 23, 59, tzinfo=datetime.UTC)
        return [SimpleNamespace(commit_id=SHA, created_at=when)]


class FakeFilesApi:
    """Stand-in for `HfApi.list_repo_files`: a fixed list of names."""

    def __init__(self, names: list[str]) -> None:
        self.names = names

    def list_repo_files(self, repo_id, repo_type, revision):
        assert (repo_id, repo_type, revision) == (hub.REPO_ID, "dataset", SHA)
        return self.names


class FakeDownload:
    """Stand-in for `hf_hub_download`: logs each call, returns a cache path."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def __call__(self, repo_id, filename, repo_type, revision):
        self.calls.append((repo_id, filename, repo_type, revision))
        return f"/cache/{filename}"


def refuse(revision):
    raise ConnectionError("no network")


def refuse_table(commit):
    raise ConnectionError("no network")


@pytest.fixture(autouse=True)
def no_quality(monkeypatch):
    """No test reads the quality table from the Hub unless it sets one."""
    monkeypatch.setattr(hub, "fetch_quality", refuse_table)


@pytest.fixture(autouse=True)
def no_actors(monkeypatch):
    """No test reads the table of the groups from the Hub unless it sets one."""
    monkeypatch.setattr(hub, "fetch_actors", refuse_table)


@pytest.fixture
def no_months(monkeypatch):
    """The Hub has no month file at the commit of the read."""
    monkeypatch.setattr(hub, "fetch_month_ends", lambda commit, folder: {})


@pytest.fixture
def snapshot(tmp_path):
    folder = tmp_path / "snapshot"
    folder.mkdir()
    pd.DataFrame({"event_id": ["old:1"]}).to_parquet(folder / EVENTS_FILE)
    (folder / hub.SNAPSHOT_INFO).write_text(
        json.dumps({"revision": "a" * 40, "date": "2026-11-20"}), encoding="utf-8"
    )
    return folder


def test_a_good_read_gives_the_revision_and_the_date(
    tmp_path, monkeypatch, snapshot, no_months
):
    path = tmp_path / "events.parquet"
    pd.DataFrame({"event_id": ["new:1", "new:2"]}).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, SHA, "2026-11-26"))
    published = hub.load_published("main", snapshot)
    assert published.events["event_id"].tolist() == ["new:1", "new:2"]
    assert (published.revision, published.date) == (SHA, "2026-11-26")
    assert not published.from_snapshot
    assert published.failure == ""


def test_a_failed_read_gives_the_snapshot(monkeypatch, snapshot, caplog):
    monkeypatch.setattr(hub, "fetch", refuse)
    published = hub.load_published("main", snapshot)
    assert published.events["event_id"].tolist() == ["old:1"]
    assert (published.revision, published.date) == ("a" * 40, "2026-11-20")
    assert published.from_snapshot
    assert published.failure == hub.UNREACHABLE
    assert "Could not read" in caplog.text


def test_a_failed_read_with_a_last_good_read_keeps_its_data_and_gives_the_cause(
    tmp_path, monkeypatch, snapshot, no_months, caplog
):
    path = tmp_path / "events.parquet"
    pd.DataFrame({"event_id": ["new:1"]}).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, SHA, "2026-11-26"))
    quality = pd.DataFrame({"source": ["eodi"]})
    context = {"stanford": (datetime.date(2025, 1, 1), datetime.date(2025, 6, 1))}
    monkeypatch.setattr(hub, "fetch_quality", lambda commit: quality)
    actors = pd.DataFrame({"actor": ["APT28"]})
    monkeypatch.setattr(hub, "fetch_actors", lambda commit: actors)
    layer = pd.DataFrame({"cell_id": [3]})
    monkeypatch.setattr(hub, "fetch_layer", lambda commit: layer)
    monkeypatch.setattr(hub, "read_context", lambda commit: context)
    good = hub.load_published("main", snapshot)

    monkeypatch.setattr(hub, "fetch", refuse)
    first = hub.load_published("main", snapshot, good)

    assert first.events is good.events
    assert (first.revision, first.date) == (SHA, "2026-11-26")
    assert first.quality is quality
    assert first.actors is actors
    assert first.layer is layer
    assert first.context is good.context
    assert not first.from_snapshot
    assert first.failure == hub.UNREACHABLE
    assert "keeping the last good read" in caplog.text


class RevisionNotFound(Exception):
    """Stands for the Hub answer "Invalid rev id"."""


def test_an_unknown_revision_is_not_a_connection_failure(monkeypatch, snapshot):
    def unknown(revision):
        raise RevisionNotFound("Invalid rev id: nosuchtag")

    monkeypatch.setattr(hub, "fetch", unknown)
    published = hub.load_published("nosuchtag", snapshot)
    assert published.from_snapshot
    assert published.failure == hub.UNREADABLE


def test_an_unreadable_file_is_not_a_connection_failure(
    tmp_path, monkeypatch, snapshot
):
    path = tmp_path / "events.parquet"
    path.write_text("not a parquet file", encoding="utf-8")
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, SHA, "2026-11-26"))
    published = hub.load_published("main", snapshot)
    assert published.from_snapshot
    assert published.failure == hub.UNREADABLE


def test_a_snapshot_with_no_info_file_has_an_unknown_revision(snapshot):
    (snapshot / hub.SNAPSHOT_INFO).unlink()
    published = hub.read_snapshot(snapshot)
    assert (published.revision, published.date) == ("unknown", "")
    assert published.context == {"stanford": None, "euvsdisinfo": None}
    assert published.actors is None


def test_no_snapshot_and_no_hub_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(hub, "fetch", refuse)
    with pytest.raises(FileNotFoundError):
        hub.load_published("main", tmp_path)


def test_fetch_downloads_the_file_at_the_resolved_commit(monkeypatch, tmp_path):
    api = FakeCommitsApi()
    download = FakeDownload()
    monkeypatch.setattr("huggingface_hub.HfApi", lambda: api)
    monkeypatch.setattr("huggingface_hub.hf_hub_download", download)
    path, commit, committed = hub.fetch("v2.1.0")
    assert api.listed == [(hub.REPO_ID, "dataset", "v2.1.0")]
    assert download.calls == [(hub.REPO_ID, "events.parquet", "dataset", SHA)]
    assert (path.name, commit, committed) == ("events.parquet", SHA, "2026-11-26")


def test_the_revision_is_main_unless_the_variable_is_set(monkeypatch):
    monkeypatch.delenv(hub.REVISION_VARIABLE, raising=False)
    assert hub.configured_revision() == "main"
    monkeypatch.setenv(hub.REVISION_VARIABLE, "v2.1.0")
    assert hub.configured_revision() == "v2.1.0"
    monkeypatch.setenv(hub.REVISION_VARIABLE, "")
    assert hub.configured_revision() == "main"


def test_the_snapshot_folder_follows_its_variable(monkeypatch, tmp_path):
    monkeypatch.delenv(hub.SNAPSHOT_VARIABLE, raising=False)
    assert hub.snapshot_dir() == hub.SNAPSHOT_DIR
    monkeypatch.setenv(hub.SNAPSHOT_VARIABLE, str(tmp_path))
    assert hub.snapshot_dir() == tmp_path


TABLES = [
    pytest.param("quality", "fetch_quality", "quality.parquet", id="quality"),
    pytest.param("actors", "fetch_actors", "threat_actors.parquet", id="groups"),
]
LAYER = pytest.param("layer", "fetch_layer", "gnss_layer.parquet", id="layer")
REAL_FETCH_LAYER = hub.fetch_layer
REAL_FETCHES = {"fetch_quality": hub.fetch_quality, "fetch_actors": hub.fetch_actors}


@pytest.mark.parametrize(("field", "fetcher", "file"), [*TABLES, LAYER])
def test_a_good_read_carries_each_table_read_at_the_commit_of_the_events(
    tmp_path, monkeypatch, snapshot, no_months, field, fetcher, file
):
    path = tmp_path / "events.parquet"
    pd.DataFrame({"event_id": ["new:1"]}).to_parquet(path)
    table = pd.DataFrame({"source": ["eodi"]})
    asked = []

    def fetch_table(commit):
        asked.append(commit)
        return table

    monkeypatch.setattr(hub, "fetch", lambda revision: (path, SHA, "2026-11-26"))
    monkeypatch.setattr(hub, fetcher, fetch_table)
    assert getattr(hub.load_published("main", snapshot), field) is table
    assert asked == [SHA]


@pytest.mark.parametrize(("field", "fetcher", "file"), [*TABLES, LAYER])
def test_a_missing_table_logs_a_warning_and_does_not_fail_the_read(
    tmp_path, monkeypatch, snapshot, no_months, caplog, field, fetcher, file
):
    path = tmp_path / "events.parquet"
    pd.DataFrame({"event_id": ["new:1"]}).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, SHA, "2026-11-26"))
    monkeypatch.setattr(hub, fetcher, refuse_table)
    published = hub.load_published("main", snapshot)
    assert getattr(published, field) is None
    assert not published.from_snapshot
    assert f"Could not read {file}" in caplog.text


@pytest.mark.parametrize(("field", "fetcher", "file"), TABLES)
def test_a_table_is_downloaded_from_its_file_at_the_commit(
    monkeypatch, tmp_path, field, fetcher, file
):
    path = tmp_path / "table.parquet"
    pd.DataFrame({"source": ["eodi"]}).to_parquet(path)
    calls = []

    def download(repo_id, filename, repo_type, revision):
        calls.append((repo_id, filename, repo_type, revision))
        return path

    monkeypatch.setattr("huggingface_hub.hf_hub_download", download)
    table = REAL_FETCHES[fetcher](SHA)
    assert calls == [(hub.REPO_ID, file, "dataset", SHA)]
    assert table["source"].tolist() == ["eodi"]


PARIS = "841fb47ffffffff"


def layer_rows(cells):
    return pd.DataFrame(
        {
            "period": "30d",
            "first_day": datetime.date(2026, 11, 1),
            "last_day": datetime.date(2026, 11, 30),
            "h3_index": cells,
            "low_quality_percent": 12.5,
            "low_quality_count": 1,
            "total_aircraft_count": 8,
            "days_with_data": 3,
        }
    )


def test_the_layer_gives_each_cell_the_id_of_its_place_in_the_shapes_file():
    ids = {"a": 0, "b": 1, PARIS: 2}

    layer = hub.layer_ids(layer_rows([PARIS, "a"]), ids)

    assert layer["cell_id"].tolist() == [2, 0]
    assert "h3_index" not in layer.columns
    assert layer["cell_id"].dtype.itemsize == 1
    assert layer["total_aircraft_count"].dtype.itemsize == 1


def test_a_layer_row_whose_cell_has_no_shape_is_dropped_and_logged(caplog):
    layer = hub.layer_ids(layer_rows(["a", "zz"]), {"a": 0})

    assert layer["cell_id"].tolist() == [0]
    assert layer["cell_id"].dtype.kind == "i"
    assert layer["cell_id"].dtype.itemsize == 1
    assert "1 rows whose cell is not in the shapes file" in caplog.text


def test_the_layer_file_is_downloaded_at_the_commit_and_read_with_the_ids_of_the_table(
    monkeypatch, tmp_path
):
    path = tmp_path / "layer.parquet"
    layer_rows([PARIS]).to_parquet(path)
    calls = []

    def download(repo_id, filename, repo_type, revision):
        calls.append((repo_id, filename, repo_type, revision))
        return path

    monkeypatch.setattr("huggingface_hub.hf_hub_download", download)
    layer = REAL_FETCH_LAYER(SHA)

    assert calls == [(hub.REPO_ID, "gnss_layer.parquet", "dataset", SHA)]
    assert layer["cell_id"].tolist() == [gnss_cells.cell_ids()[PARIS]]
    assert sorted(layer.columns) == [
        "cell_id",
        "days_with_data",
        "first_day",
        "last_day",
        "low_quality_count",
        "period",
        "total_aircraft_count",
    ]


def write_month(path, days, **options):
    pd.DataFrame({"day": days, "h3_index": ["840000fffffffff"] * len(days)}).to_parquet(
        path, index=False, **options
    )


def test_the_first_and_newest_day_come_from_the_statistics_of_the_end_files(tmp_path):
    old, new = tmp_path / "old.parquet", tmp_path / "new.parquet"
    write_month(old, [datetime.date(2026, 10, 31), datetime.date(2026, 10, 30)])
    write_month(new, [datetime.date(2026, 11, 2), datetime.date(2026, 11, 3)])

    first, last = hub.day_bounds({"t/2026-11.parquet": new, "t/2026-10.parquet": old})

    assert (first, last) == (datetime.date(2026, 10, 30), datetime.date(2026, 11, 3))


def test_a_month_file_with_rows_and_no_statistics_has_no_bounds(tmp_path):
    """A reader of the rows would find the days: the bounds use the statistics."""
    path = tmp_path / "rows.parquet"
    write_month(path, [datetime.date(2026, 10, 30)], write_statistics=False)

    with pytest.raises(UserError, match="no statistics for day"):
        hub.day_bounds({"t/2026-10.parquet": path})


@pytest.mark.parametrize(
    ("month_ends", "expected"),
    [
        (create_autospec(hub.fetch_month_ends, return_value={}), {}),
        (
            create_autospec(
                hub.fetch_month_ends, side_effect=ConnectionError("no network")
            ),
            {"stanford": None, "euvsdisinfo": None},
        ),
    ],
    ids=["no-month-file", "read-error"],
)
def test_read_context_lists_a_source_only_with_month_files(
    monkeypatch, month_ends, expected
):
    monkeypatch.setattr(hub, "fetch_month_ends", month_ends)

    assert hub.read_context(SHA) == expected


def test_fetch_month_ends_downloads_the_oldest_and_the_newest_month_file(monkeypatch):
    names = [
        "events.parquet",
        "t/2026-11.parquet",
        "t/2026-09.parquet",
        "t/2026-10.parquet",
        "t/notes.parquet",
        "other/2026-01.parquet",
    ]
    download = FakeDownload()
    monkeypatch.setattr("huggingface_hub.HfApi", lambda: FakeFilesApi(names))
    monkeypatch.setattr("huggingface_hub.hf_hub_download", download)

    files = hub.fetch_month_ends(SHA, "t")

    assert sorted(files) == ["t/2026-09.parquet", "t/2026-11.parquet"]
    assert sorted((call[1], call[3]) for call in download.calls) == [
        ("t/2026-09.parquet", SHA),
        ("t/2026-11.parquet", SHA),
    ]


def dashboard_modules() -> list[str]:
    """The names of the warm-up list of the entry, read from its source."""
    tree = ast.parse((ROOT / "src" / "start.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "DASHBOARD_MODULES":
            return list(ast.literal_eval(node.value))
    raise AssertionError("DASHBOARD_MODULES not found in src/start.py")


def test_dashboard_modules_do_not_import_pipeline_readers():
    """The dashboard reads Parquet files: it must not pay for the data run's readers."""
    names = [name for name in dashboard_modules() if name.startswith("tracker.")]
    code = (
        "import importlib, sys\n"
        f"for name in {names!r}:\n"
        "    importlib.import_module(name)\n"
        "print([m for m in ('openpyxl', 'duckdb', 'streamlit', 'brotli', 'h3', 'rapidfuzz') if m in sys.modules])\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout.strip() == "[]"


def fake_quality(commit):
    return pd.DataFrame({"source": ["leiden"]})


def test_an_exact_read_gives_the_events_the_quality_table_and_the_commit_date(
    monkeypatch, tmp_path
):
    path = tmp_path / "events.parquet"
    pd.DataFrame({"id": [1, 2]}).to_parquet(path)
    asked = []
    monkeypatch.setattr(
        hub,
        "fetch",
        lambda revision: (asked.append(revision), path, SHA, "2026-11-26")[1:],
    )
    monkeypatch.setattr(hub, "fetch_quality", fake_quality)

    published = hub.read_exact("v2.1.0")

    assert asked == ["v2.1.0"]
    assert (published.revision, published.date, published.from_snapshot) == (
        SHA,
        "2026-11-26",
        False,
    )
    assert published.events["id"].tolist() == [1, 2]
    assert published.quality["source"].tolist() == ["leiden"]


def test_an_exact_read_whose_events_fail_raises_naming_the_dataset_and_the_revision(
    monkeypatch,
):
    monkeypatch.setattr(hub, "fetch", refuse)

    with pytest.raises(UserError, match=rf"{hub.REPO_ID} at v2.1.0"):
        hub.read_exact("v2.1.0")


def test_an_exact_read_whose_quality_table_fails_raises_naming_the_dataset_and_the_revision(
    monkeypatch, tmp_path
):
    path = tmp_path / "events.parquet"
    pd.DataFrame({"id": [1]}).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, SHA, "2026-11-26"))
    monkeypatch.setattr(hub, "fetch_quality", refuse)

    with pytest.raises(UserError, match=rf"quality.parquet of {hub.REPO_ID} at main"):
        hub.read_exact("main")


def test_two_layer_traces_of_one_loaded_revision_read_the_layer_file_once(
    tmp_path, monkeypatch, snapshot, no_months
):
    path = tmp_path / "events.parquet"
    pd.DataFrame({"event_id": ["new:1"]}).to_parquet(path)
    monkeypatch.setattr(hub, "fetch", lambda revision: (path, SHA, "2026-11-26"))
    asked = []

    def fetch_layer(commit):
        asked.append(commit)
        return hub.layer_ids(layer_rows([PARIS]), gnss_cells.cell_ids())

    monkeypatch.setattr(hub, "fetch_layer", fetch_layer)
    published = hub.load_published("main", snapshot)

    traces = [
        charts.gnss_hover(
            charts.GnssLayer(published.layer, "/small.geojson", "/larger.geojson", {}),
            gnss_coarse.coarse_rows(published.layer),
            dark,
        )
        for dark in (False, True)
    ]

    assert asked == [SHA]
    assert [t.locations.tolist() for t in traces] == [
        [gnss_cells.cell_ids()[PARIS]]
    ] * 2
