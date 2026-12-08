"""The shared GET: what the source servers see, and what the callers read."""

import io
from unittest.mock import create_autospec

import pytest

from tracker import http


class Response(io.BytesIO):
    """The part of an `urlopen` answer that `get` reads, as a context manager."""

    status = 203

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def urlopen(monkeypatch):
    """Replace `urllib.request.urlopen` by a fake with its signature."""

    def fake(url, data=None, timeout=None):
        return Response(b"body")

    mock = create_autospec(http.urllib.request.urlopen, side_effect=fake)
    monkeypatch.setattr(http.urllib.request, "urlopen", mock)
    return mock


def test_get_sends_the_user_agent_and_returns_the_bytes_and_the_status(urlopen):
    answer = http.get("https://example.org/a")

    request = urlopen.call_args.args[0]
    assert request.full_url == "https://example.org/a"
    assert request.get_header("User-agent") == "hybrid-tracker (open-data dashboard)"
    assert answer == (b"body", 203)


@pytest.mark.parametrize(
    ("kwargs", "timeout"),
    [({}, 60), ({"timeout": 120}, 120)],
    ids=["default", "given"],
)
def test_get_waits_60_s_unless_the_caller_gives_a_timeout(urlopen, kwargs, timeout):
    http.get("https://example.org/a", **kwargs)

    assert urlopen.call_args.kwargs["timeout"] == timeout
