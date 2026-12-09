"""The transport of the EUvsDisinfo client, against a local HTTPS server."""

import http.server
import json
import ssl
import threading
import time

import pytest

from tracker.errors import UserError
from tracker.http import USER_AGENT
from tracker.sources import euvsdisinfo

KEY = "fake-key-4f9a"
RESULT = {"content": [{"type": "text", "text": "[]"}]}


def response(result=RESULT, id=1):
    return {"jsonrpc": "2.0", "id": id, "result": result}


def reply_json(handler, message=None, status=200):
    body = json.dumps(response() if message is None else message).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def reply_events(handler, messages, then=None, eol="\n"):
    """Send events as a stream with no end, then run `then` to keep it open."""
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.end_headers()
    for message in messages:
        text = f"event: message\ndata: {json.dumps(message)}\n\n"
        handler.wfile.write(text.replace("\n", eol).encode())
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

    assert not [v for v in (url, key) if v and v in str(error.value)]


def test_address_with_a_bad_port_fails_cleanly_before_any_request(monkeypatch):
    monkeypatch.setenv("EUVSDISINFO_API_URL", "https://localhost:abc/mcp")
    monkeypatch.setenv("EUVSDISINFO_API_KEY", KEY)

    with pytest.raises(OSError) as error:
        euvsdisinfo.call_cases(3, 0)

    assert str(error.value) == "euvsdisinfo cases, connect: failed (ValueError)"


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
def test_json_answer_gives_the_result_and_the_body(server, secrets):
    answer = call(server)

    assert answer.result == RESULT
    assert json.loads(answer.body) == response()


@pytest.mark.enable_socket
@pytest.mark.parametrize("eol", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_stream_gives_the_response_with_the_id_and_stops_reading_there(
    server, secrets, eol
):
    notification = {"jsonrpc": "2.0", "method": "notifications/progress"}
    other = response({"content": []}, id=7)
    server.script = staticmethod(
        lambda handler: reply_events(
            handler, [notification, other, response()], server.wait, eol
        )
    )

    started = time.monotonic()
    answer = call(server, deadline=5)

    assert answer.result == RESULT
    assert time.monotonic() - started < 3
    assert b"notifications/progress" in answer.body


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


def text_answer(handler):
    handler.send_response(200)
    handler.send_header("Content-Type", "text/plain")
    handler.send_header("Content-Length", "2")
    handler.end_headers()
    handler.wfile.write(b"ok")


def unauthorized(handler):
    reply_json(
        handler,
        {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": MESSAGE}},
        status=401,
    )


MESSAGE = f"denied {KEY} at localhost"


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
            lambda handler: text_answer(handler),
            "no response with the id",
            id="content-type-neither-json-nor-stream",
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

    assert len(str(error.value)) == 300
    assert tail[:5] not in str(error.value)


def drip(handler, wait):
    reply_events(handler, [])
    try:
        for _ in range(500):
            handler.wfile.write(b": still here\n")
            handler.wfile.flush()
            time.sleep(0.02)
    except OSError:
        pass


@pytest.mark.enable_socket
@pytest.mark.parametrize(
    "script",
    [
        pytest.param(lambda handler, wait: wait(handler), id="no-answer"),
        pytest.param(drip, id="stream-with-bytes-and-no-response"),
    ],
)
def test_call_fails_at_the_deadline(server, secrets, script):
    server.script = staticmethod(lambda handler: script(handler, server.wait))

    started = time.monotonic()
    with pytest.raises(OSError, match="within 0.5 s") as error:
        call(server, deadline=0.5)

    assert time.monotonic() - started < 3
    assert_clean(error, secrets)


@pytest.mark.enable_socket
def test_slow_connect_leaves_no_time_for_a_stream_that_drips_bytes(
    server, secrets, monkeypatch
):
    real = euvsdisinfo.socket.create_connection

    def slow_connect(*args, **kwargs):
        time.sleep(0.6)
        return real(*args, **kwargs)

    monkeypatch.setattr(euvsdisinfo.socket, "create_connection", slow_connect)
    server.script = staticmethod(lambda handler: drip(handler, server.wait))

    started = time.monotonic()
    with pytest.raises(OSError, match="within 0.5 s"):
        call(server, deadline=0.5)

    assert time.monotonic() - started < 2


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
