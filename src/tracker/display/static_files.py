"""The hash and notice helpers that the scripts of `src/static/` files share.

The scripts `scripts/cut_country_map.py`, `scripts/make_basemap_styles.py`,
`scripts/make_gnss_cells.py` and `scripts/make_country_outline.py` write files
that the browser fetches from `/app/static/`. Each file name, or the name of its
folder, holds a hash of its content, so a new file never comes from an old copy
in a browser, and each script owns the one entry of `NOTICE.txt` that starts with
its file prefix.
"""

import hashlib
import json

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
