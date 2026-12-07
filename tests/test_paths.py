"""The folders of the repository hold the files that the code reads from them."""

import pytest

from tracker import paths


@pytest.mark.parametrize(
    ("folder", "pattern"),
    [
        pytest.param(paths.ROOT, "pyproject.toml", id="root"),
        pytest.param(paths.SQL_DIR, "*.sql", id="sql"),
        pytest.param(paths.CURATION_DIR, "merges.csv", id="curation"),
        pytest.param(paths.CARDS_DIR, "versions-open.md", id="cards"),
    ],
)
def test_each_folder_holds_its_known_file(folder, pattern):
    assert list(folder.glob(pattern))
