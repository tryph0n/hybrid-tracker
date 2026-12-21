"""A local store backend that records what each commit holds and each path read."""

from collections.abc import Mapping

from tracker.store import LocalBackend


class RecordingBackend(LocalBackend):
    """A local backend that keeps the files of each commit, in order, and the paths read.

    `commits` holds one dict of path to bytes for each commit; `reads` holds each
    path passed to `read`. A test clears them after its setup.
    """

    def __init__(self, root):
        super().__init__(root)
        self.commits: list[dict[str, bytes]] = []
        self.reads: list[str] = []

    def read(self, path):
        self.reads.append(path)
        return super().read(path)

    def commit(self, files: Mapping[str, bytes], message: str) -> None:
        self.commits.append(dict(files))
        super().commit(files, message)
