"""The write rule of the clean store: `records.commit_clean`."""

import pytest

from tracker import records
from tracker.layout import lineage_path
from tracker.store import LocalBackend, Store


class RecordingBackend(LocalBackend):
    def __init__(self, root):
        super().__init__(root)
        self.commits: list[dict[str, bytes]] = []

    def commit(self, files, message):
        self.commits.append(dict(files))
        super().commit(files, message)


@pytest.fixture
def store(tmp_path):
    return Store(RecordingBackend(tmp_path))


@pytest.mark.parametrize(
    ("tables", "sizes"),
    [(3, [4]), (4, [4, 2])],
    ids=["at the limit: one commit", "one file over: two commits"],
)
def test_the_changed_table_files_and_the_record_stay_under_the_file_limit(
    store, monkeypatch, tables, sizes
):
    monkeypatch.setattr(records, "MAX_FILES_PER_COMMIT", 4)
    files = {f"clean/s/{n}.parquet": b"x%d" % n for n in range(tables)}

    written = records.commit_clean("s", {"rows": tables}, files, store)

    assert written == sorted(files)
    commits = store.backend.commits
    assert [len(commit) for commit in commits] == sizes
    assert all(lineage_path("s") in commit for commit in commits)
    assert {path for commit in commits for path in commit} == {
        *files,
        lineage_path("s"),
    }
