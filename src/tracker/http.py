"""One HTTP GET and one User-Agent text for every source and reference dataset."""

import hashlib
import json
import urllib.request
from typing import Any, NamedTuple

from tracker.errors import UserError

USER_AGENT = "hybrid-tracker (open-data dashboard)"
TIMEOUT = 60


class Answer(NamedTuple):
    """The body of an answer as served, and its HTTP status."""

    content: bytes
    status: int


def get(url: str, *, timeout: int = TIMEOUT) -> Answer:
    """Send one GET with the User-Agent text and read the whole answer.

    Args:
        url: The URL to request. A redirect is followed.
        timeout: Seconds to wait for the server.

    Returns:
        The bytes as served and the HTTP status of the final answer.

    Raises:
        OSError: The request failed, or the server answered outside 2xx.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return Answer(response.read(), response.status)


def get_json(url: str) -> Any:
    """Read a JSON answer (60 s timeout)."""
    return json.loads(get(url).content)


def check_digest(content: bytes, algorithm: str, expected: str, what: str) -> None:
    """Stop unless the digest of `content` is the expected one.

    Args:
        content: The bytes that were downloaded.
        algorithm: A `hashlib` name, for example `md5` or `sha256`.
        expected: The hex digest that the source or the project pins.
        what: The subject of the error message: it names what was downloaded.

    Raises:
        UserError: The digest differs. The message holds `what`, the algorithm
            and the two digests.
    """
    digest = hashlib.new(algorithm, content).hexdigest()
    if digest != expected:
        raise UserError(f"{what} has {algorithm} {digest}, not {expected}")
