"""Raw store client: keeps each source payload as fetched, with a manifest.

Layout of ``docs/decisions/0003-storage.md``: payloads under
``raw/<source>/<YYYY>/<MM>/<DD>/<file>``, and one JSON Lines manifest per
source and month at ``raw/<source>/<YYYY>/<MM>/manifest.jsonl``. Two back ends
sit behind one interface: a local folder (tests, development) and the private
Hugging Face dataset (pipeline). ``open_store`` picks one from the environment.
"""

import hashlib
import json
import logging
import os
import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from tracker import clock
from tracker.layout import MONTH_FILE_PATH_PATTERN

if TYPE_CHECKING:
    from huggingface_hub import HfApi

logger = logging.getLogger(__name__)

BACKEND_VAR = "TRACKER_STORE"
LOCAL_DIR_VAR = "TRACKER_STORE_DIR"
HF_REPO_VAR = "TRACKER_STORE_REPO"
DEFAULT_HF_REPO = "sam-bot/hybrid-tracker-raw"
MANIFEST_NAME = "manifest.jsonl"
SEGMENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
MAX_FILES_PER_COMMIT = 99
MONTH_FILE_PATH = re.compile(MONTH_FILE_PATH_PATTERN)
"""Path of a month file of a context table, read with one listing of its folder."""


class StoreError(Exception):
    """The store could not be read or written."""


class StoreQuotaError(StoreError):
    """The store refused a commit with HTTP 403: treated as a full private quota."""


class Backend(Protocol):
    """Where the store keeps its files: a local folder or a Hugging Face dataset."""

    def read(self, path: str) -> bytes | None:
        """Return the file at `path`, or None if it does not exist."""

    def children(self, prefix: str) -> list[str]:
        """Return the names of the entries directly under the folder `prefix`."""

    def commit(self, files: Mapping[str, bytes], message: str) -> None:
        """Write all `files` (path to bytes) together."""


@dataclass(frozen=True)
class Payload:
    """One downloaded file of a source, with the HTTP status of its download."""

    source: str
    name: str
    content: bytes
    url: str
    status: int
    decoded: bytes | None = None
    """The file that `content` is a compressed form of. The store compares the
    SHA-256 of this file, not of `content`, so the same file compressed another
    way is not a new payload. None when `content` is the file itself."""


class LocalBackend:
    """Files in a folder on disk."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def read(self, path: str) -> bytes | None:
        """Return the file at `path`, or None if it does not exist."""
        target = self.root / path
        return target.read_bytes() if target.is_file() else None

    def children(self, prefix: str) -> list[str]:
        """Return the sorted names of the entries directly under the folder `prefix`."""
        folder = self.root / prefix
        return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []

    def commit(self, files: Mapping[str, bytes], message: str) -> None:
        """Write all `files` (path to bytes) to the folder. `message` is not used."""
        for path, content in files.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)


def hub_gave_no_answer(error: BaseException) -> bool:
    """Tell if an error means that the Hub gave no answer.

    This holds for a failed or timed out connection, a missing cached copy
    (`LocalEntryNotFoundError`: the Hub gave no answer and the cache has no
    copy, not that the file is missing), a transport error of the HTTP client,
    and an HTTP answer of 500 or more. Any other error, such as an HTTP 401 or
    404 or an unknown revision, is an answer that says no.
    """
    import httpx2
    from huggingface_hub.errors import HfHubHTTPError, LocalEntryNotFoundError

    if isinstance(
        error,
        ConnectionError
        | TimeoutError
        | LocalEntryNotFoundError
        | httpx2.TransportError,
    ):
        return True
    return isinstance(error, HfHubHTTPError) and error.response.status_code >= 500


@contextmanager
def _hub_answers(action: str) -> Iterator[None]:
    """Turn "the Hub did not answer" into a `StoreError`.

    Other errors of the Hub, such as a missing file, pass through.
    """
    try:
        yield
    except Exception as exc:
        if not hub_gave_no_answer(exc):
            raise
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status is not None and status >= 500:
            raise StoreError(f"The Hub failed with HTTP {status} ({action})") from exc
        raise StoreError(f"The Hub gave no answer ({action}): {exc}") from exc


class HfBackend:
    """Private Hugging Face dataset. `api` is an `HfApi`, or a fake in tests.

    The backend fixes one commit of the dataset at its first read, listing or
    commit, and reads and lists at that commit. The content of a commit never
    changes, so a file already in the disk cache is read with no request. After
    its own commit the backend moves to the commit that the write returns; after
    a failed commit it asks the Hub for the latest commit again. Every write of a
    step goes through `commit`, and the `data` concurrency group makes the job
    the only writer, so no other change can come in between.

    The folders `clean/<name>/` of month files are read from one listing with the
    hash of each file: a file whose hash is in the cache folder `blobs/` is read
    from the disk with no request. Memory holds only the commit id and the
    listings with their hashes.
    """

    def __init__(
        self, api: "HfApi", repo_id: str, cache_dir: Path | str | None = None
    ) -> None:
        from huggingface_hub import constants

        self.api = api
        self.repo_id = repo_id
        self.cache_dir = Path(cache_dir or constants.HF_HUB_CACHE)
        self._commit: str | None = None
        self._listings: dict[str, dict[str, str | None]] = {}

    def _pin(self) -> str:
        """Return the commit of the step. The first call asks the Hub for the latest one.

        `dataset_info` raises when the Hub does not answer. `resolve_revision` and
        `snapshot_download` without a commit id fall back to the commit saved in
        the cache with no error, so they are not used here.

        Raises:
            StoreError: The Hub gave no answer.
        """
        if self._commit is None:
            from huggingface_hub import constants

            with _hub_answers("latest commit"):
                sha = self.api.dataset_info(
                    self.repo_id,
                    expand=["sha"],
                    timeout=constants.HF_HUB_ETAG_TIMEOUT,
                ).sha
            if not sha:
                raise StoreError(f"The Hub gave no commit id for {self.repo_id}")
            self._commit = sha
        return self._commit

    def _forget(self) -> None:
        self._commit = None
        self._listings.clear()

    def _listing(self, folder: str, commit: str) -> dict[str, str | None]:
        """Entries of a folder at `commit`: name to the hash of the file (None for a folder)."""
        from huggingface_hub import RepoFile
        from huggingface_hub.errors import RemoteEntryNotFoundError

        if folder not in self._listings:
            try:
                with _hub_answers(f"listing of {folder}"):
                    entries = list(
                        self.api.list_repo_tree(
                            self.repo_id,
                            path_in_repo=folder,
                            revision=commit,
                            repo_type="dataset",
                        )
                    )
            except RemoteEntryNotFoundError:
                entries = []
            self._listings[folder] = {
                entry.path.rsplit("/", 1)[-1]: (
                    (entry.lfs.sha256 if entry.lfs else entry.blob_id)
                    if isinstance(entry, RepoFile)
                    else None
                )
                for entry in entries
            }
        return self._listings[folder]

    def read(self, path: str) -> bytes | None:
        """Return the file at `path` at the commit of the step, or None if it does not exist.

        Raises:
            StoreError: The Hub gave no answer and the file is not in the cache.
        """
        from huggingface_hub.errors import RemoteEntryNotFoundError
        from huggingface_hub.file_download import repo_folder_name

        commit = self._pin()
        if MONTH_FILE_PATH.fullmatch(path):
            folder, _, name = path.rpartition("/")
            entries = self._listing(folder, commit)
            if name not in entries:
                return None
            repo_dir = repo_folder_name(repo_id=self.repo_id, repo_type="dataset")
            blob = self.cache_dir / repo_dir / "blobs" / str(entries[name])
            if blob.is_file():
                return blob.read_bytes()
        try:
            with _hub_answers(f"read of {path}"):
                local = self.api.hf_hub_download(
                    self.repo_id,
                    path,
                    repo_type="dataset",
                    revision=commit,
                    cache_dir=self.cache_dir,
                )
        except RemoteEntryNotFoundError:
            return None
        return Path(local).read_bytes()

    def children(self, prefix: str) -> list[str]:
        """Return the sorted names of the entries directly under the folder `prefix`.

        Raises:
            StoreError: The Hub gave no answer.
        """
        return sorted(self._listing(prefix, self._pin()))

    def commit(self, files: Mapping[str, bytes], message: str) -> None:
        """Write all `files` (path to bytes) in one commit with `message`.

        The commit has the commit of the step as its parent, so the Hub refuses it
        when another writer changed the dataset since. After it, the backend
        reads and lists at the new commit.

        When every file already equals the head of main, the Hub library sends no
        commit and checks no parent; the pin moves to that head.

        Raises:
            StoreQuotaError: The hub refused the commit with HTTP 403.
            StoreError: The Hub refused the commit because the dataset changed.
        """
        from huggingface_hub import CommitOperationAdd
        from huggingface_hub.errors import HfHubHTTPError

        parent = self._pin()
        operations = [
            CommitOperationAdd(path_in_repo=path, path_or_fileobj=content)
            for path, content in files.items()
        ]
        try:
            info = self.api.create_commit(
                repo_id=self.repo_id,
                repo_type="dataset",
                operations=operations,
                commit_message=message,
                parent_commit=parent,
            )
        except HfHubHTTPError as exc:
            self._forget()
            status = exc.response.status_code
            if status == 403:
                raise StoreQuotaError(
                    f"Commit to {self.repo_id} refused with HTTP 403. The private quota "
                    "(100 GB, history included) may be full: deleting files does not free it. "
                    "No retry was made."
                ) from exc
            if status in (409, 412):
                raise StoreError(
                    f"Commit to {self.repo_id} refused with HTTP {status}: the dataset "
                    f"changed after commit {parent}. Nothing was written."
                ) from exc
            raise
        except Exception:
            self._forget()
            raise
        self._commit = info.oid
        self._listings.clear()


class Store:
    """The raw files of the sources and their manifests, on a backend."""

    def __init__(self, backend: Backend) -> None:
        self.backend = backend

    def save(self, payload: Payload) -> dict[str, Any]:
        """Save one payload. Return its manifest line."""
        return self.save_many([payload])[0]

    def save_many(
        self, payloads: Sequence[Payload], extra: Mapping[str, bytes] | None = None
    ) -> list[dict[str, Any]]:
        """Save payloads in one commit. Return one manifest line per payload.

        A payload identical to the latest stored one of the same source and file
        is not written again: only its manifest line is added, with `stored` false.
        The files of `extra` (path to bytes) go in the same commit and count in
        the limit of `MAX_FILES_PER_COMMIT`.
        """
        now = clock.utc_now()
        fetched_at = now.isoformat()
        manifests: dict[str, list[dict[str, Any]]] = {}
        files: dict[str, bytes] = dict(extra or {})
        lines: list[dict[str, Any]] = []
        for payload in payloads:
            _check_segment("source", payload.source)
            _check_segment("name", payload.name)
            month = f"raw/{payload.source}/{now:%Y}/{now:%m}"
            path = manifests_path(month)
            if path not in manifests:
                manifests[path] = self._read_manifest(path)
            compared = payload.content if payload.decoded is None else payload.decoded
            digest = hashlib.sha256(compared).hexdigest()
            previous = self._latest_line(payload.source, payload.name, manifests)
            stored = previous is None or previous["sha256"] != digest
            line: dict[str, Any] = {
                "source": payload.source,
                "name": payload.name,
                "sha256": digest,
                "url": payload.url,
                "fetched_at": fetched_at,
                "status": payload.status,
                "stored": stored,
                "path": previous["path"] if previous and not stored else None,
            }
            if stored:
                line["path"] = payload_path(
                    month, now.day, payload.name, now, manifests[path]
                )
                files[line["path"]] = payload.content
            manifests[path].append(line)
            lines.append(line)
        for path, entries in manifests.items():
            files[path] = "".join(
                json.dumps(e, sort_keys=True) + "\n" for e in entries
            ).encode()
        if len(files) > MAX_FILES_PER_COMMIT:
            raise StoreError(
                f"{len(files)} files in one commit: keep it under {MAX_FILES_PER_COMMIT + 1}"
            )
        self.backend.commit(
            files, f"raw: {len(payloads)} payload(s) fetched at {fetched_at}"
        )
        logger.info(
            "Saved %d payload(s), %d file(s) written", len(payloads), len(files)
        )
        return lines

    def manifest(self, source: str) -> list[dict[str, Any]]:
        """Return all manifest lines of a source, oldest first."""
        lines: list[dict[str, Any]] = []
        for path in self._manifest_paths(source):
            lines.extend(self._read_manifest(path))
        return lines

    def payloads(self, source: str) -> list[dict[str, Any]]:
        """Return the manifest lines of the stored payloads of a source, oldest first."""
        return [line for line in self.manifest(source) if line["stored"]]

    def latest(self, source: str, name: str) -> bytes | None:
        """Return the latest stored payload of a source and file, or None."""
        line = self._latest_line(source, name, {})
        if line is None:
            return None
        return self.read_payload(line["path"])

    def read_payload(self, path: str) -> bytes:
        """Return the payload at a path of the manifest.

        Raises:
            StoreError: The file is missing.
        """
        content = self.backend.read(path)
        if content is None:
            raise StoreError(f"Manifest points to a missing payload: {path}")
        return content

    def _latest_line(
        self, source: str, name: str, pending: Mapping[str, list[dict[str, Any]]]
    ) -> dict[str, Any] | None:
        """Latest stored line of a file: pending lines of this save first, then the store."""
        for entries in reversed(list(pending.values())):
            for pending_line in reversed(entries):
                if (
                    pending_line["source"] == source
                    and pending_line["name"] == name
                    and pending_line["stored"]
                ):
                    return dict(pending_line)
        for path in reversed(self._manifest_paths(source)):
            if path in pending:
                continue
            for stored_line in reversed(self._read_manifest(path)):
                if stored_line["name"] == name and stored_line["stored"]:
                    return dict(stored_line)
        return None

    def _manifest_paths(self, source: str) -> list[str]:
        """Manifest paths of a source that exist, oldest month first."""
        paths = []
        for year in self.backend.children(f"raw/{source}"):
            if not year.isdigit():
                continue
            for month in self.backend.children(f"raw/{source}/{year}"):
                if month.isdigit():
                    paths.append(manifests_path(f"raw/{source}/{year}/{month}"))
        return sorted(paths)

    def _read_manifest(self, path: str) -> list[dict[str, Any]]:
        raw = self.backend.read(path)
        if raw is None:
            return []
        return [json.loads(row) for row in raw.decode().splitlines() if row]


def _check_segment(label: str, value: str) -> None:
    if not SEGMENT_RE.fullmatch(value):
        raise StoreError(
            f"Invalid payload {label} {value!r}: use letters, digits, '.', '_' and '-', "
            "starting with a letter or digit"
        )


def manifests_path(month_folder: str) -> str:
    """Path of the manifest file in a month folder."""
    return f"{month_folder}/{MANIFEST_NAME}"


def payload_path(
    month: str, day: int, name: str, now: Any, month_lines: list[dict[str, Any]]
) -> str:
    """Path of a payload. A second payload of the same file on one day gets the time in its name."""
    taken = {line["path"] for line in month_lines}
    path = f"{month}/{day:02d}/{name}"
    if path in taken:
        stem, dot, suffix = name.rpartition(".")
        stamp = f"{now:%H%M%S}"
        base = f"{stem}-{stamp}" if dot else f"{name}-{stamp}"
        ending = f".{suffix}" if dot else ""
        path = f"{month}/{day:02d}/{base}{ending}"
        counter = 1
        while path in taken:
            counter += 1
            path = f"{month}/{day:02d}/{base}-{counter}{ending}"
    return path


def open_store(env: Mapping[str, str] | None = None) -> Store:
    """Build the store chosen by `TRACKER_STORE`: `local` or `hf`."""
    env = os.environ if env is None else env
    kind = env.get(BACKEND_VAR)
    if kind == "local":
        folder = env.get(LOCAL_DIR_VAR)
        if not folder:
            raise StoreError(f"{LOCAL_DIR_VAR} must name the folder of the local store")
        return Store(LocalBackend(Path(folder)))
    if kind == "hf":
        from huggingface_hub import HfApi

        return Store(HfBackend(HfApi(), env.get(HF_REPO_VAR, DEFAULT_HF_REPO)))
    raise StoreError(f"{BACKEND_VAR} must be 'local' or 'hf', got {kind!r}")
