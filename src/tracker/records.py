"""Lineage and failure records of the sources, kept in the raw store.

`ingest` writes them, and `tracker.pipeline.quality` reads them. The event
ingest and the Stanford and EUvsDisinfo adapters write their table files and
their lineage record with `commit_clean`, the one write rule of the clean store.
They live here so that an adapter does not import a data-run module.
"""

import hashlib
import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

import pandas as pd

from tracker import clock, provenance
from tracker.errors import UserError
from tracker.layout import failure_path, lineage_path
from tracker.store import MAX_FILES_PER_COMMIT, Store


def check_in_manifest(
    name: str, files: Mapping[str, bytes], store: Store
) -> dict[str, dict[str, Any]]:
    """Check that each file is in the manifest of the store, by name and hash.

    Args:
        name: Key of `SOURCES`.
        files: Payload file name to bytes. For a source that the store keeps
            compressed (Stanford), the decoded files: the manifest holds their
            hash.
        store: The raw store, whose manifest gives the path of each payload.

    Returns:
        The newest manifest entry of each file, by file name.

    Raises:
        UserError: A payload is not in the manifest of the store.
    """
    manifest = store.manifest(name)
    entries = {}
    for file in sorted(files):
        digest = hashlib.sha256(files[file]).hexdigest()
        line = next(
            (
                entry
                for entry in reversed(manifest)
                if entry["name"] == file and entry["sha256"] == digest
            ),
            None,
        )
        if line is None:
            raise UserError(f"{name}: {file} is not in the manifest of the store")
        entries[file] = line
    return entries


def lineage(
    name: str,
    files: Mapping[str, bytes],
    store: Store,
    rows: int,
    updated_by_source: str | None,
) -> dict[str, Any]:
    """Describe where the clean table of one source comes from.

    Args:
        name: Key of `SOURCES`.
        files: Payload file name to bytes, the ones that make the table.
            For a source that the store keeps compressed (Stanford), the decoded
            files: the manifest holds their hash, and the `sha256` of the record
            is then the hash of the decoded file, not of the file at `path`.
        store: The raw store, whose manifest gives the path of each payload.
        rows: Number of rows of the table.
        updated_by_source: The date of the last change that the source gives, or
            None. The caller reads it from the registry, which the kernel does
            not import.

    Returns:
        A record with `source`, `rows`, `code_commit` (None outside a workflow
        run), `downloaded_at` (the time of the newest download of these
        payloads, from the manifest), `updated_by_source` (the argument of that
        name) and `payloads`: the file name, the path in the raw store and the
        SHA-256 of each payload.

    Raises:
        UserError: A payload is not in the manifest of the store.
    """
    entries = check_in_manifest(name, files, store)
    payloads = []
    downloads = []
    for file in sorted(files):
        line = entries[file]
        payloads.append(
            {
                "name": file,
                "path": line["path"],
                "sha256": hashlib.sha256(files[file]).hexdigest(),
            }
        )
        downloads.append(pd.Timestamp(line["fetched_at"]))
    return {
        "source": name,
        "rows": rows,
        "code_commit": provenance.code_commit(),
        "downloaded_at": max(downloads).isoformat() if downloads else None,
        "updated_by_source": updated_by_source,
        "payloads": payloads,
    }


DOWNLOAD_MARK = "during_download"


@contextmanager
def downloading() -> Iterator[None]:
    """Mark an error that the download of a source raises, and let it go on.

    The error keeps its type and its text: the mark only tells `run` that the
    download failed, not a step after it (mapping, validation, shrink guard).
    """
    try:
        yield
    except Exception as error:
        setattr(error, DOWNLOAD_MARK, True)
        raise


def read_failure(name: str, store: Store) -> dict[str, Any] | None:
    """The error of the last refresh of one source, or None if it succeeded.

    A record that has no `download` field (written before it existed) counts as
    a failure after the download.
    """
    stored = store.backend.read(failure_path(name))
    if stored is None:
        return None
    record = dict(json.loads(stored))
    if record["error"] is None:
        return None
    if "download" not in record:
        record["download"] = False
        record["refresh_error"] = record["error"]
        record["refresh_failed_at"] = record["failed_at"]
    return record


def write_failure(
    name: str, error: str | None, store: Store, download: bool = False
) -> None:
    """Record the result of a refresh: its error, or None when it succeeded.

    Args:
        name: Key of `SOURCES`.
        error: The error, None when the refresh succeeded.
        store: The raw store.
        download: The download failed. The error of the last refresh that failed
            after a download stays in the record, with its time, until a refresh
            succeeds.

    A success writes nothing when no error is recorded.
    """
    previous = read_failure(name, store)
    if error is None and previous is None:
        return
    failed_at = None if error is None else clock.utc_now().isoformat()
    refresh_error, refresh_failed_at = None, None
    if error is not None and not download:
        refresh_error, refresh_failed_at = error, failed_at
    elif error is not None and previous is not None:
        refresh_error = previous["refresh_error"]
        refresh_failed_at = previous["refresh_failed_at"]
    record = {
        "source": name,
        "error": error,
        "failed_at": failed_at,
        "download": download,
        "refresh_error": refresh_error,
        "refresh_failed_at": refresh_failed_at,
    }
    store.backend.commit(
        {failure_path(name): encode_lineage(record)},
        f"failures: {name}",
    )


def encode_lineage(record: Mapping[str, Any]) -> bytes:
    """The bytes of a lineage record: sorted keys, one trailing newline."""
    return (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()


def read_lineage(name: str, store: Store) -> dict[str, Any] | None:
    """The lineage record of one source in the store, or None if it has none."""
    stored = store.backend.read(lineage_path(name))
    return None if stored is None else dict(json.loads(stored))


def without_commit(record: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """A record without its code commit, which changes at each run."""
    if record is None:
        return None
    return {key: value for key, value in record.items() if key != "code_commit"}


def clean_files(
    name: str, record: Mapping[str, Any], tables: Mapping[str, bytes], store: Store
) -> dict[str, bytes]:
    """The files to write to the clean store for one source.

    Args:
        name: Key of `SOURCES`.
        record: The lineage record of the whole write.
        tables: Table file path to bytes.
        store: The raw store, which holds the clean store.

    Returns:
        The table files whose bytes differ from the stored ones, with the record,
        when at least one table file changed; the record alone when only it
        changed, compared without `code_commit`; else nothing.
    """
    changed = {
        path: content
        for path, content in tables.items()
        if store.backend.read(path) != content
    }
    if changed or without_commit(read_lineage(name, store)) != without_commit(record):
        return {**changed, lineage_path(name): encode_lineage(record)}
    return {}


def commit_clean(
    name: str, record: Mapping[str, Any], tables: Mapping[str, bytes], store: Store
) -> list[str]:
    """Write the files of `clean_files`, in commits of at most `MAX_FILES_PER_COMMIT`.

    Each commit holds the record and at most `MAX_FILES_PER_COMMIT - 1` table
    files, because `Backend.commit` checks no limit. A run that stops between two
    commits leaves the record next to table files not yet written; the next write
    of the same tables writes them, as only the files whose bytes differ are
    written.

    Args:
        name: Key of `SOURCES`.
        record: The lineage record of the whole write.
        tables: Table file path to bytes.
        store: The raw store, which holds the clean store.

    Returns:
        The table file paths written, sorted.
    """
    files = clean_files(name, record, tables, store)
    if not files:
        return []
    encoded = {lineage_path(name): files.pop(lineage_path(name))}
    paths = sorted(files)
    size = MAX_FILES_PER_COMMIT - 1
    for start in range(0, len(paths), size):
        batch = paths[start : start + size]
        store.backend.commit(
            {**{path: files[path] for path in batch}, **encoded},
            f"clean: {name} table, {len(batch)} file(s)",
        )
    if not paths:
        store.backend.commit(encoded, f"clean: {name} lineage record")
    return paths
