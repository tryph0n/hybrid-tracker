"""The base class of an event source (parent issue #392)."""

import pytest

from tracker.sources.base import EventSource


class Minimal(EventSource):
    key = "minimal"

    def extract(self):
        return []

    def normalize(self, files):
        raise NotImplementedError

    def updated_by_source(self, files):
        return None


def test_a_subclass_with_no_date_step_fails_when_it_is_created():
    class NoDate(EventSource):
        key = "no_date"

        def extract(self):
            return []

        def normalize(self, files):
            raise NotImplementedError

    with pytest.raises(TypeError, match="updated_by_source"):
        NoDate()


def test_download_gives_a_payload_with_the_key_the_asked_url_and_the_status(serve_http):
    url = "https://example.org/file.csv"
    serve = serve_http({url: (b"a,b\n", 203)})

    payload = Minimal().download("file.csv", url, timeout=5)

    assert (payload.source, payload.name, payload.content) == (
        "minimal",
        "file.csv",
        b"a,b\n",
    )
    assert (payload.url, payload.status) == (url, 203)
    serve.assert_called_once_with(url, timeout=5)
