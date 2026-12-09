"""EUvsDisinfo: one call of the `cases` tool of the provider's MCP server.

The server address and the key are the secrets `EUVSDISINFO_API_URL` and
`EUVSDISINFO_API_KEY`. The key travels in a header, over `https` only. No error
that leaves this module holds the key, the address or its host.
"""

import http.client
import json
import os
import re
import socket
import ssl
import threading
import uuid
from collections.abc import Iterator
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from tracker.errors import UserError
from tracker.http import USER_AGENT

URL_VARIABLE = "EUVSDISINFO_API_URL"
KEY_VARIABLE = "EUVSDISINFO_API_KEY"
DEADLINE = 20.0
MASK = "[masked]"
REQUEST_ID = 1
MESSAGE_LIMIT = 200


class ToolAnswer(NamedTuple):
    """The answer of one call."""

    result: Any
    """The `result` member of the JSON-RPC response with the id of the request."""
    body: bytes
    """The bytes read, as served: the whole JSON body, or the stream up to the
    response."""


def read_secrets() -> tuple[str, str]:
    """Read the address and the key at each call.

    Raises:
        UserError: A secret is unset or empty, or the address does not start
            with `https://`. The message names the variable, never a value.
    """
    values = {name: os.environ.get(name, "") for name in (URL_VARIABLE, KEY_VARIABLE)}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise UserError(f"euvsdisinfo: {' and '.join(missing)} not set or empty")
    url = values[URL_VARIABLE]
    if not url.startswith("https://"):
        raise UserError(f"euvsdisinfo: {URL_VARIABLE} does not start with https://")
    return url, values[KEY_VARIABLE]


def events(response: http.client.HTTPResponse) -> Iterator[tuple[str, bytes]]:
    """Read a Server-Sent Events stream, one event at a time.

    Yields:
        The data of each event, and the bytes read so far. The generator is
        lazy: a caller that stops at an event reads nothing more.
    """
    read = bytearray()
    data: list[str] = []
    while line := response.readline():
        read += line
        text = line.decode("utf-8", "replace").rstrip("\r\n")
        if text:
            if text.startswith("data:"):
                data.append(text[5:].removeprefix(" "))
        elif data:
            yield "\n".join(data), bytes(read)
            data = []
    if data:
        yield "\n".join(data), bytes(read)


def is_response(message: Any) -> bool:
    """Tell whether a JSON value is the JSON-RPC response to the request."""
    return (
        isinstance(message, dict)
        and message.get("id") == REQUEST_ID
        and ("result" in message or "error" in message)
    )


def find_response(
    response: http.client.HTTPResponse,
) -> tuple[dict[str, Any], bytes] | None:
    """Find the JSON-RPC response with the id of the request in an answer.

    Args:
        response: An answer, with its headers read. A stream is read only up
            to the response.

    Returns:
        The response and the bytes read, or None when the answer has none.

    """
    kind = response.getheader("Content-Type", "").split(";")[0].strip().lower()
    if kind == "text/event-stream":
        for data, read in events(response):
            try:
                message = json.loads(data)
            except ValueError:
                continue
            if is_response(message):
                return message, read
        return None
    if kind == "application/json":
        body = response.read()
        try:
            message = json.loads(body)
        except ValueError:
            return None
        return (message, body) if is_response(message) else None
    return None


def describe(error: Any) -> str:
    """Name the code and the message of a JSON-RPC `error` member."""
    if not isinstance(error, dict):
        return "JSON-RPC error with no code"
    message = str(error.get("message", ""))[:MESSAGE_LIMIT]
    return f"JSON-RPC error {error.get('code')}: {message}"


def rpc_error(body: bytes) -> str:
    """Name the JSON-RPC error in the body of a failed HTTP answer, if any.

    The body is JSON or an event stream. Returns an empty string when it holds
    no `error` member.
    """
    candidates = [body.decode("utf-8", "replace")]
    candidates += [
        line[5:] for line in candidates[0].splitlines() if line.startswith("data:")
    ]
    for text in candidates:
        try:
            message = json.loads(text)
        except ValueError:
            continue
        if isinstance(message, dict) and "error" in message:
            return ", " + describe(message["error"])
    return ""


def connect(
    host: str,
    port: int,
    context: ssl.SSLContext | None,
    deadline: float,
    sockets: list[socket.socket],
) -> http.client.HTTPSConnection:
    """Open the TLS connection, keeping the open socket in `sockets`.

    The socket is in the list before the handshake, so the deadline can cut a
    handshake that does not end.
    """
    raw = socket.create_connection((host, port), timeout=deadline)
    sockets.append(raw)
    secure = (context or ssl.create_default_context()).wrap_socket(
        raw, server_hostname=host, do_handshake_on_connect=False
    )
    sockets[:] = [secure]
    secure.do_handshake()
    connection = http.client.HTTPSConnection(host, port)
    connection.sock = secure
    return connection


def call_cases(
    limit: int,
    offset: int,
    *,
    context: ssl.SSLContext | None = None,
    deadline: float = DEADLINE,
) -> ToolAnswer:
    """Send one call of the `cases` tool, in the stateless mode.

    The request asks for JSON or an event stream, with a session id that it
    makes and no `initialize`. It follows no redirect. The whole call, from the
    connection to the last byte read, ends within `deadline`.

    Args:
        limit: The number of cases to ask for.
        offset: The number of cases to skip.
        context: The TLS context. Default: the system roots, with the
            certificate and the host name checked.
        deadline: Seconds for the whole call.

    Returns:
        The `result` member of the response and the bytes read.

    Raises:
        UserError: A secret is unset or empty, or the address is not `https`.
            No request is sent.
        OSError: The call failed (a connection or TLS error, the deadline, a
            status other than 200, a JSON-RPC `error`, no response). The text
            is fixed and holds none of the secrets, and the first error is
            hidden (`from None`), because it can hold the host.
    """
    url, key = read_secrets()
    parts = urlsplit(url)
    host = parts.hostname or ""
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": REQUEST_ID,
            "method": "tools/call",
            "params": {
                "name": "cases",
                "arguments": {"limit": limit, "offset": offset},
            },
        }
    ).encode()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "mcp-session-id": str(uuid.uuid4()),
        "X-API-Key": key,
        "User-Agent": USER_AGENT,
        "Connection": "close",
    }
    target = parts.path or "/"
    if parts.query:
        target = f"{target}?{parts.query}"

    expired = threading.Event()
    sockets: list[socket.socket] = []

    def cut() -> None:
        expired.set()
        for sock in sockets:
            try:
                socket.socket.shutdown(sock, socket.SHUT_RDWR)
            except OSError:
                pass

    timer = threading.Timer(deadline, cut)
    timer.start()
    step = "connect"
    try:
        connection = connect(host, parts.port or 443, context, deadline, sockets)
        step = "request"
        connection.request("POST", target, body, headers)
        response = connection.getresponse()
        step = "read"
        if response.status != 200:
            detail = f"HTTP {response.status}"
            if not 300 <= response.status < 400:
                detail += rpc_error(response.read())
        elif (found := find_response(response)) is None:
            detail = "HTTP 200, no response with the id of the request"
        elif "error" in found[0]:
            detail = f"HTTP 200, {describe(found[0]['error'])}"
        else:
            return ToolAnswer(found[0]["result"], found[1])
    except (OSError, http.client.HTTPException) as error:
        if expired.is_set():
            detail = f"no complete answer within {deadline:g} s"
        else:
            detail = f"failed ({type(error).__name__})"
    finally:
        timer.cancel()
        for sock in sockets:
            sock.close()
    pattern = "|".join(
        re.escape(secret) for secret in sorted([key, url, host], key=len, reverse=True)
    )
    text = f"euvsdisinfo cases, {step}: {detail}"
    raise OSError(re.sub(pattern, MASK, text, flags=re.IGNORECASE)) from None
