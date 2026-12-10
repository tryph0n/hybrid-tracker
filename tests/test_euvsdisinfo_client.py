"""The transport of the EUvsDisinfo client, against a local HTTPS server."""

import contextlib
import copy
import http.server
import json
import pathlib
import socket
import ssl
import threading
import time
import traceback

import pytest

from tracker.errors import UserError
from tracker.http import USER_AGENT
from tracker.sources import euvsdisinfo

KEY = "fake-key-4f9a"
RECORDED = json.loads(
    (pathlib.Path(__file__).parent / "fixtures" / "euvsdisinfo_cases.json").read_text()
)
RESULT = RECORDED["result"]
CASES = RESULT["structuredContent"]["cases"]


def response(result=RESULT, id=1):
    return {"jsonrpc": "2.0", "id": id, "result": result}


def reply_json(handler, message=None, status=200, kind="application/json"):
    body = json.dumps(response() if message is None else message).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", kind)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def event_stream(messages, eol="\n"):
    text = "".join(f"event: message\ndata: {json.dumps(m)}\n\n" for m in messages)
    return text.replace("\n", eol).encode()


def reply_events(handler, messages, then=None, eol="\n"):
    """Send events in one write, as a stream with no end; `then` keeps it open."""
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.end_headers()
    handler.wfile.write(event_stream(messages, eol))
    handler.wfile.flush()
    if then:
        then(handler)


@pytest.fixture
def server(tls_certificate):
    """A local HTTPS server: `requests` lists what it got, `script` answers."""
    cert, key = tls_certificate
    requests = []
    release = threading.Event()

    class Server:
        script = staticmethod(reply_json)

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            requests.append(
                (self.path, self.headers, json.loads(self.rfile.read(length)))
            )
            Server.script(self)

        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(cert, key)
    httpd.socket = tls.wrap_socket(httpd.socket, server_side=True)
    thread = threading.Thread(
        target=httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    Server.requests = requests
    Server.port = httpd.server_address[1]
    Server.wait = staticmethod(lambda handler: release.wait(10))
    Server.context = ssl.create_default_context(cafile=str(cert))
    yield Server
    release.set()
    httpd.shutdown()
    thread.join()
    httpd.server_close()


@pytest.fixture
def secrets(monkeypatch, server):
    """Set the fake secrets: the address uses the host name of the certificate."""
    url = f"https://localhost:{server.port}/mcp"
    monkeypatch.setenv(euvsdisinfo.URL_VARIABLE, url)
    monkeypatch.setenv(euvsdisinfo.KEY_VARIABLE, KEY)
    return url


def call(server, **options):
    return euvsdisinfo.call_cases(3, 6, context=server.context, **options)


def assert_clean(error, url):
    """The error holds no secret, and its traceback shows no earlier error."""
    assert KEY not in str(error.value)
    assert url not in str(error.value)
    assert "localhost" not in str(error.value)
    assert error.value.__cause__ is None
    assert error.value.__suppress_context__ is True


@pytest.mark.parametrize(
    ("url", "key", "named"),
    [
        pytest.param("https:///mcp", KEY, "EUVSDISINFO_API_URL", id="url-no-host"),
        pytest.param("https:// /mcp", KEY, "EUVSDISINFO_API_URL", id="url-space-host"),
        pytest.param(None, KEY, "EUVSDISINFO_API_URL", id="url-unset"),
        pytest.param("", KEY, "EUVSDISINFO_API_URL", id="url-empty"),
        pytest.param(
            "https://localhost:1/mcp", None, "EUVSDISINFO_API_KEY", id="key-unset"
        ),
        pytest.param(
            "https://localhost:1/mcp", "", "EUVSDISINFO_API_KEY", id="key-empty"
        ),
        pytest.param(
            "https://localhost:1/mcp",
            "bad\nkey",
            "EUVSDISINFO_API_KEY",
            id="key-newline",
        ),
        pytest.param(
            "https://localhost:1/mcp",
            "k\u00e9y",
            "EUVSDISINFO_API_KEY",
            id="key-non-ascii",
        ),
        pytest.param(
            "https://localhost:1/m\ncp", KEY, "EUVSDISINFO_API_URL", id="url-newline"
        ),
        pytest.param(
            "https://[fake-host.test]/mcp",
            KEY,
            "EUVSDISINFO_API_URL",
            id="url-bad-host-in-brackets",
        ),
        pytest.param(
            "https://localhost:abc/mcp", KEY, "EUVSDISINFO_API_URL", id="url-bad-port"
        ),
    ],
)
def test_missing_secret_raises_before_any_request_and_names_it(
    monkeypatch, url, key, named
):
    for name, value in (("EUVSDISINFO_API_URL", url), ("EUVSDISINFO_API_KEY", key)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    with pytest.raises(UserError, match=named) as error:
        euvsdisinfo.call_cases(3, 0)

    hidden = (url, key, "localhost", "fake-host")
    assert not [v for v in hidden if v and v in str(error.value)]
    shown = traceback.TracebackException.from_exception(error.value, compact=True)
    assert (shown.__cause__, shown.__context__) == (None, None)


def test_plain_http_address_raises_before_any_request_without_the_address(monkeypatch):
    monkeypatch.setenv("EUVSDISINFO_API_URL", "http://localhost:1/mcp")
    monkeypatch.setenv("EUVSDISINFO_API_KEY", KEY)

    with pytest.raises(UserError, match="https://") as error:
        euvsdisinfo.call_cases(3, 0)

    assert "localhost" not in str(error.value)


@pytest.mark.enable_socket
def test_request_carries_the_key_in_a_header_and_not_in_the_address(server, secrets):
    call(server)

    path, headers, body = server.requests[0]
    assert path == "/mcp"
    assert headers["X-API-Key"] == KEY
    assert headers["Accept"] == "application/json, text/event-stream"
    assert headers["User-Agent"] == USER_AGENT
    assert headers["mcp-session-id"]
    assert body["method"] == "tools/call"
    assert body["params"] == {"name": "cases", "arguments": {"limit": 3, "offset": 6}}
    assert len(server.requests) == 1


@pytest.mark.enable_socket
def test_json_answer_gives_the_cases_and_the_body(server, secrets):
    answer = call(server)

    assert len(answer.cases) == 3
    assert answer.cases == CASES
    assert answer.body == json.dumps(response()).encode()


@pytest.mark.enable_socket
@pytest.mark.parametrize("eol", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_stream_gives_the_same_cases_and_stops_reading_at_the_response(
    server, secrets, eol
):
    notification = {"jsonrpc": "2.0", "method": "notifications/progress"}
    other = response({"content": []}, id=7)
    later = {"jsonrpc": "2.0", "method": "notifications/message"}
    server.script = staticmethod(
        lambda handler: reply_events(
            handler, [notification, other, response(), later], server.wait, eol
        )
    )

    started = time.monotonic()
    answer = call(server, deadline=5)

    assert answer.cases == CASES
    assert time.monotonic() - started < 3
    assert answer.body == event_stream([notification, other, response()], eol)


class Reads:
    """An answer whose `read1` returns the given chunks, one per call."""

    def __init__(self, *chunks):
        self.chunks = list(chunks)

    def read1(self, n=-1):
        return self.chunks.pop(0) if self.chunks else b""


def test_events_take_a_cr_and_an_lf_in_two_reads_as_one_line_end():
    reads = Reads(b"data: a\r", b"\ndata: b\r\n\r\n")

    assert list(euvsdisinfo.events(reads)) == [("a\nb", b"data: a\r\ndata: b\r\n\r\n")]


@pytest.mark.enable_socket
def test_redirect_fails_and_is_not_followed(server, secrets):
    def redirect(handler):
        handler.send_response(302)
        handler.send_header("Location", "/elsewhere")
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    server.script = staticmethod(redirect)

    with pytest.raises(OSError, match="HTTP 302"):
        call(server)

    assert [path for path, _, _ in server.requests] == ["/mcp"]


def unauthorized(handler):
    reply_json(
        handler,
        {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": MESSAGE}},
        status=401,
    )


MESSAGE = f"denied {KEY} at localhost"


def split_event_failure(handler):
    """A 401 event stream: one JSON error on two `data:` lines, with a U+2028."""
    error = {"code": -32001, "message": f"{MESSAGE}\u2028end"}
    text = json.dumps(
        {"jsonrpc": "2.0", "id": None, "error": error}, ensure_ascii=False
    )
    first, second = text.split(', "error"')
    body = f'event: message\ndata: {first},\ndata: "error"{second}\n\n'.encode()
    handler.send_response(401)
    handler.send_header("Content-Type", "text/event-stream")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def recorded_with(**changes):
    """The recorded result, with members set, or removed when the value is None."""
    result = copy.deepcopy(RESULT)
    for name, value in changes.items():
        if value is None:
            del result[name]
        else:
            result[name] = value
    return response(result)


@pytest.mark.enable_socket
@pytest.mark.parametrize(
    ("script", "expected"),
    [
        pytest.param(
            unauthorized,
            "HTTP 401, JSON-RPC error -32001: denied \\[masked\\] at \\[masked\\]$",
            id="401",
        ),
        pytest.param(
            lambda handler: reply_json(handler, {}, status=500),
            "HTTP 500",
            id="500-without-error-member",
        ),
        pytest.param(
            split_event_failure,
            "HTTP 401, JSON-RPC error -32001: denied \\[masked\\] at \\[masked\\]\u2028end$",
            id="401-event-stream-on-two-data-lines",
        ),
        pytest.param(
            lambda handler: reply_json(
                handler,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "error": {"code": -32603, "message": MESSAGE},
                },
            ),
            "HTTP 200, JSON-RPC error -32603: denied \\[masked\\] at \\[masked\\]$",
            id="rpc-error-in-200",
        ),
        pytest.param(
            lambda handler: reply_events(handler, [response(id=9)]),
            "no response with the id",
            id="stream-ends-without-the-response",
        ),
        pytest.param(
            lambda handler: reply_json(handler, kind="text/plain"),
            "no response with the id",
            id="content-type-neither-json-nor-stream",
        ),
        pytest.param(
            lambda handler: reply_json(handler, recorded_with(isError=True)),
            "HTTP 200, tool result with isError true$",
            id="result-with-is-error",
        ),
        pytest.param(
            lambda handler: reply_json(handler, response("text")),
            "HTTP 200, result is not an object$",
            id="result-not-an-object",
        ),
        pytest.param(
            lambda handler: reply_json(handler, recorded_with(content=None)),
            "recorded answer$",
            id="result-without-content",
        ),
        pytest.param(
            lambda handler: reply_json(handler, recorded_with(structuredContent=[])),
            "recorded answer$",
            id="structured-content-not-an-object",
        ),
        pytest.param(
            lambda handler: reply_json(
                handler, recorded_with(structuredContent={"cases": {}})
            ),
            "recorded answer$",
            id="cases-not-a-list",
        ),
        pytest.param(
            lambda handler: reply_json(
                handler, {"jsonrpc": "2.0", "id": 5, "result": {}}
            ),
            "no response with the id",
            id="json-with-another-id",
        ),
    ],
)
def test_failed_answers_raise_a_clean_error(server, secrets, script, expected):
    server.script = staticmethod(script)

    with pytest.raises(OSError, match=expected) as error:
        call(server)

    assert_clean(error, secrets)


@pytest.mark.enable_socket
@pytest.mark.parametrize("tail", [KEY, "localhost"], ids=["key", "host"])
def test_message_is_masked_before_it_is_cut(server, secrets, tail):
    long_message = "x" * 240 + tail
    server.script = staticmethod(
        lambda handler: reply_json(
            handler,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "error": {"code": -32603, "message": long_message},
            },
        )
    )

    with pytest.raises(OSError) as error:
        call(server)

    assert str(error.value) == (
        "euvsdisinfo cases, read: HTTP 200, JSON-RPC error -32603: " + "x" * 240 + "[m"
    )


def silent(handler, ended):
    """Send no answer; set `ended` when the client ends the connection."""
    with contextlib.suppress(OSError):
        handler.rfile.read(1)
    ended.set()


def drip(handler, ended):
    """Send bytes and no response; set `ended` when the client ends the stream."""
    reply_events(handler, [])
    try:
        for _ in range(500):
            handler.wfile.write(b": still here\n")
            handler.wfile.flush()
            time.sleep(0.02)
    except OSError:
        ended.set()


@pytest.mark.enable_socket
@pytest.mark.parametrize(
    "script",
    [
        pytest.param(silent, id="no-answer"),
        pytest.param(drip, id="stream-with-bytes-and-no-response"),
    ],
)
def test_call_fails_at_the_deadline_and_ends_the_connection(server, secrets, script):
    ended = threading.Event()
    server.script = staticmethod(lambda handler: script(handler, ended))

    started = time.monotonic()
    with pytest.raises(OSError, match="within 0.5 s") as error:
        call(server, deadline=0.5)
    elapsed = time.monotonic() - started

    assert elapsed < 3
    assert ended.wait(5)
    assert_clean(error, secrets)


@pytest.mark.enable_socket
def test_slow_name_lookup_ends_the_call_at_the_deadline_and_a_later_socket_closes(
    monkeypatch,
):
    listener = socket.create_server(("127.0.0.1", 0))
    listener.settimeout(5)
    release = threading.Event()
    real = socket.getaddrinfo

    def slow_lookup(host, port, *args, **kwargs):
        release.wait(5)
        return real("127.0.0.1", listener.getsockname()[1], *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", slow_lookup)
    monkeypatch.setenv("EUVSDISINFO_API_URL", "https://fake-host.test/mcp")
    monkeypatch.setenv("EUVSDISINFO_API_KEY", KEY)

    started = time.monotonic()
    with pytest.raises(OSError) as error:
        euvsdisinfo.call_cases(3, 0, deadline=0.5)
    elapsed = time.monotonic() - started
    release.set()
    late, _ = listener.accept()
    late.settimeout(5)

    assert elapsed < 3
    assert (
        str(error.value)
        == "euvsdisinfo cases, connect: no complete answer within 0.5 s"
    )
    assert late.recv(1) == b""
    late.close()
    listener.close()


@pytest.mark.enable_socket
def test_certificate_for_another_host_name_fails_cleanly(server, monkeypatch):
    url = f"https://127.0.0.1:{server.port}/mcp"
    monkeypatch.setenv("EUVSDISINFO_API_URL", url)
    monkeypatch.setenv("EUVSDISINFO_API_KEY", KEY)

    with pytest.raises(OSError) as error:
        call(server)

    assert (
        str(error.value)
        == "euvsdisinfo cases, connect: failed (SSLCertVerificationError)"
    )
    assert error.value.__suppress_context__ is True
    assert server.requests == []
