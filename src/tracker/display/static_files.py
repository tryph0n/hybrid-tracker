"""The hash, notice and write helpers that the scripts of `src/static/` files share.

The scripts `scripts/cut_country_map.py`, `scripts/make_basemap_styles.py`,
`scripts/make_gnss_cells.py` and `scripts/make_country_outline.py` write files
that the browser fetches from `/app/static/`. Each file name, or the name of its
folder, holds a hash of its content, so a new file never comes from an old copy
in a browser, and each script owns the one entry of `NOTICE.txt` that starts with
its file prefix.
"""

import hashlib
import json
import shutil
from pathlib import Path

from tracker.errors import UserError

HASH_LENGTH = 12


def serialize(value: object) -> bytes:
    """Compact JSON."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def hashed_name(content: bytes, prefix: str, suffix: str) -> str:
    """The name of a file: the prefix, the first 12 hex digits of the SHA-256, the suffix.

    Args:
        content: The bytes of the file, with their final newline.
        prefix: The start of the name, for example `countries-`.
        suffix: The end of the name, with its dot, for example `.geojson`.
    """
    return f"{prefix}{hashlib.sha256(content).hexdigest()[:HASH_LENGTH]}{suffix}"


def merge_notice(old: str | None, entry: str, prefix: str) -> str:
    """Put the entry of one script in the text of `NOTICE.txt`.

    The entries are separated by a blank line. The entry of the script is the one
    that starts with `prefix`: it is replaced in its place, and every other entry
    stays as it is. With no such entry, the new one goes at the top.

    Args:
        old: The text of `NOTICE.txt`, or None when the file does not exist.
        entry: The new entry, with its final newline.
        prefix: The prefix of the file names of the script.

    Returns:
        The new text of `NOTICE.txt`.

    Raises:
        UserError: When the text holds more than one entry of the script.
    """
    if not old:
        return entry
    blocks = old.split("\n\n")
    own = [i for i, block in enumerate(blocks) if block.startswith(prefix)]
    if len(own) > 1:
        raise UserError(
            f"NOTICE.txt holds {len(own)} entries that start with {prefix!r}; "
            "keep one and run the script again"
        )
    if not own:
        return f"{entry}\n{old}"
    block = blocks[own[0]]
    blocks[own[0]] = entry.rstrip("\n") + block[len(block.rstrip("\n")) :]
    return "\n\n".join(blocks)


def write_static(
    static_dir: Path,
    prefix: str,
    suffix: str,
    files: dict[str, bytes],
    entry: str,
    table_path: Path,
    table: object,
) -> None:
    """Write the files of one script, its notice entry and its table.

    The notice is merged first, the only step that can fail, so a run that stops
    changes no file. Then the old entries of the script are removed, then the new
    files, the notice and the table are written.

    Args:
        static_dir: The folder of the static files.
        prefix: The start of the names of the script: its notice entry starts
            with it, and so do the old entries that it removes.
        suffix: The end of the names of the old entries, for example `.geojson`;
            empty when they are folders. An old entry that is a folder is removed
            with its content.
        files: The bytes of each file to write, by path relative to `static_dir`.
            The folders of a path are made.
        entry: The new entry of `NOTICE.txt`, with its final newline.
        table_path: The reference JSON.
        table: The value of the reference JSON, written with a final newline.

    Raises:
        UserError: When `NOTICE.txt` holds more than one entry of the script.
    """
    notice_path = static_dir / "NOTICE.txt"
    old_notice = notice_path.read_text() if notice_path.exists() else None
    notice = merge_notice(old_notice, entry, prefix)
    static_dir.mkdir(parents=True, exist_ok=True)
    for old in static_dir.glob(f"{prefix}*{suffix}"):
        if old.is_dir():
            shutil.rmtree(old)
        else:
            old.unlink()
    for name, content in files.items():
        path = static_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    notice_path.write_text(notice)
    table_path.write_bytes(serialize(table) + b"\n")
