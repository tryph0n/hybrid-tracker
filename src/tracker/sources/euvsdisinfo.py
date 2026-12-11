"""EUvsDisinfo: the `cases` tool of the provider's MCP server, and the reads.

`call_cases` sends one call; `head_read` reads the newest pages again into the raw
store; `full_read` reads every page down to `START_DAY`; `fetch_pages` chooses
between them, and `latest_full_read` finds the newest complete full read.

The server address and the key are the secrets `EUVSDISINFO_API_URL` and
`EUVSDISINFO_API_KEY`. The key travels in a header, over `https` only. No error
that leaves this module holds the key, the address or its host.

`case_row` turns a case of the answer into a row of the table `disinformation_cases`;
`table_cases` chooses the cases of the table from the stored pages; `EUvsDisinfo` is the
context source that writes the month files and the lineage record from them.
"""

import http.client
import io
import json
import logging
import os
import re
import socket
import ssl
import threading
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple, override
from urllib.parse import SplitResult, parse_qs, urlsplit

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from tracker import clock
from tracker.clock import utc_text
from tracker.errors import UserError
from tracker.http import USER_AGENT
from tracker.layout import lineage_path
from tracker.records import (
    downloading,
    encode_lineage,
    lineage,
    read_lineage,
    without_commit,
)
from tracker.sources.base import ContextSource, translatable
from tracker.sources.countries import country_code
from tracker.store import MAX_FILES_PER_COMMIT, Payload, Store, StoreError

logger = logging.getLogger(__name__)

URL_VARIABLE = "EUVSDISINFO_API_URL"
KEY_VARIABLE = "EUVSDISINFO_API_KEY"
DEADLINE = 20.0
MASK = "[masked]"
REQUEST_ID = 1
TEXT_LIMIT = 300
FIRST_DAY = date(2000, 1, 1)
START_DAY = date(2022, 1, 1)
SOURCE = "euvsdisinfo"
TABLE = "disinformation_cases"
"""Folder of the month files in the published datasets: `<TABLE>/<YYYY>-<MM>.parquet`."""
COLUMNS = ["case_id", "day", "countries_discussed", "title", "url"]
MONTH_SCHEMA = pa.schema(
    [
        ("case_id", pa.large_string()),
        ("day", pa.date32()),
        ("countries_discussed", pa.large_string()),
        ("title", pa.large_string()),
        ("url", pa.large_string()),
    ]
)
"""Types of a month file, with rows or not (pandas cannot infer them from an empty
table)."""
PAGE_SIZE = 100
MAX_HEAD_PAGES = 30
HEAD_DAYS = 30
HEAD_GAP = (
    "euvsdisinfo: the head read reached the page cap before the cut-off, "
    "so cases may be missing"
)
MAX_FULL_PAGES = 100
SAVE_PAGES = 50
FULL_BUDGET = timedelta(minutes=8)
FULL_INTERVAL = timedelta(days=7)
FULL_CAP = (
    "euvsdisinfo: the full read reached the page cap before the end, "
    "so cases may be missing"
)
FULL_TIME = (
    "euvsdisinfo: the full read reached the time budget before the end, "
    "so cases may be missing"
)
CASE_HOST = "euvsdisinfo.eu"
REGIONS = {"EU", "Europe", "Africa", "Middle East"}
FORMER_STATES = {"USSR", "Yugoslavia", "GDR"}
COUNTRY_NAMES = {
    "Russia": ("RU",),
    "UK": ("GB",),
    "Kosovo": ("XK",),
    "US": ("US",),
    "Turkey": ("TR",),
    "Palestine": ("PS",),
    "The Netherlands": ("NL",),
    "Vatican": ("VA",),
    "Myanmar/Burma": ("MM",),
    "Georgian region of Abkhazia": ("GE",),
    "Georgian region of South Ossetia": ("GE",),
    "Baltic states": ("EE", "LV", "LT"),
}
LINE_END = re.compile(rb"\r\n|\r|\n")


class ToolAnswer(NamedTuple):
    """The answer of one call."""

    cases: list[Any]
    """The list `structuredContent.cases` of the result of the response with the id
    of the request. Each case is as the server sent it: its fields are not checked
    here."""
    body: bytes
    """The bytes read, as served: the whole JSON body, or the stream up to the
    end of the event that holds the response."""


def read_secrets() -> tuple[str, str, SplitResult, int]:
    """Read the address and the key at each call.

    Returns:
        The address, the key, the parts of the address, and its port (443 when
        the address names none).

    Raises:
        UserError: A secret is unset or empty, holds a character that is not
            printable ASCII (a control character would break the header), or
            the address does not start with `https://`, has no host, or cannot
            be parsed (a bad host in brackets, a bad port). The message names
            the variable, never a value.
    """
    values = {name: os.environ.get(name, "") for name in (URL_VARIABLE, KEY_VARIABLE)}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise UserError(f"euvsdisinfo: {' and '.join(missing)} not set or empty")
    for name, value in values.items():
        if not (value.isascii() and value.isprintable()):
            raise UserError(
                f"euvsdisinfo: {name} holds a character that is not printable ASCII"
            )
    url = values[URL_VARIABLE]
    if not url.startswith("https://"):
        raise UserError(f"euvsdisinfo: {URL_VARIABLE} does not start with https://")
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError:
        raise UserError(f"euvsdisinfo: {URL_VARIABLE} is not a valid address") from None
    if not parts.hostname or not parts.hostname.strip():
        raise UserError(f"euvsdisinfo: {URL_VARIABLE} has no host")
    return url, values[KEY_VARIABLE], parts, port


def events(response: io.BufferedIOBase) -> Iterator[tuple[str, bytes]]:
    """Read a Server-Sent Events stream, one event at a time.

    A line ends with CRLF, LF or CR, as the event-stream grammar says. A CR at
    the end of one read and an LF at the start of the next one are one line end.

    Yields:
        The data of each event, and the bytes read up to the end of that event.
        The generator is lazy: a caller that stops at an event reads nothing
        more.
    """
    read = b""
    data: list[str] = []
    start = 0
    while chunk := response.read1(65536):
        read += chunk
        if start and read[start - 1 : start + 1] == b"\r\n":
            start += 1
        for end in LINE_END.finditer(read, start):
            text = read[start : end.start()].decode("utf-8", "replace")
            start = end.end()
            if text.startswith("data:"):
                data.append(text[5:].removeprefix(" "))
            elif not text and data:
                yield "\n".join(data), read[:start]
                data = []
    if data:
        yield "\n".join(data), read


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
        The response and the bytes of the answer up to the end of the response
        (see `ToolAnswer.body`), or None when the answer has none.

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
    message = str(error.get("message", ""))
    return f"JSON-RPC error {error.get('code')}: {message}"


def message_candidates(body: bytes) -> list[str]:
    """The texts of a body that can hold a JSON message.

    They are the whole body, then the data of each event of the body read as an
    event stream: a line ends at CRLF, CR or LF only, and the `data:` lines of
    one event are one text.
    """
    return [body.decode("utf-8", "replace")] + [
        data for data, _ in events(io.BytesIO(body))
    ]


def rpc_error(body: bytes) -> str:
    """Name the JSON-RPC error in the body of a failed HTTP answer, if any.

    The body is JSON or an event stream. Returns an empty string when it holds
    no `error` member.
    """
    for text in message_candidates(body):
        try:
            message = json.loads(text)
        except ValueError:
            continue
        if isinstance(message, dict) and "error" in message:
            return ", " + describe(message["error"])
    return ""


class Sockets:
    """The open sockets of one call, which the calling thread can close."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.open: list[socket.socket] | None = []

    def keep(self, sock: socket.socket) -> None:
        """Keep an open socket, or close it at once when the sockets are closed.

        Raises:
            TimeoutError: The sockets are closed, so the caller left.
        """
        with self.lock:
            if self.open is None:
                sock.close()
                raise TimeoutError
            self.open.append(sock)

    def close(self) -> None:
        """Shut down and close each socket, so that a blocked operation ends."""
        with self.lock:
            for sock in self.open or []:
                try:
                    socket.socket.shutdown(sock, socket.SHUT_RDWR)
                except OSError:
                    pass
                sock.close()
            self.open = None


def connect(
    host: str,
    port: int,
    context: ssl.SSLContext | None,
    timeout: float,
    keep: Callable[[socket.socket], None],
) -> http.client.HTTPSConnection:
    """Open the TLS connection, giving each open socket to `keep`.

    `keep` gets the socket before the handshake, so the caller can cut a
    handshake that does not end. A connection attempt is out of reach of the
    caller, so each attempt times out after `timeout`, and a worker that the
    caller left ends too. The open socket has no timeout: only the caller ends
    a handshake or a read that does not end.

    Args:
        host: The server.
        port: The server port.
        context: The TLS context.
        timeout: Seconds for each connection attempt.
        keep: Gets each open socket.
    """
    raw = socket.create_connection((host, port), timeout=timeout)
    raw.settimeout(None)
    keep(raw)
    if context is None:
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
    secure = context.wrap_socket(
        raw, server_hostname=host, do_handshake_on_connect=False
    )
    keep(secure)
    secure.do_handshake()
    connection = http.client.HTTPSConnection(host, port)
    connection.sock = secure
    return connection


def read_cases(result: Any) -> list[Any] | str:
    """Take the cases from the `result` member of a response.

    The form is the recorded one: a result with a `content` list and a
    `structuredContent` object that holds a `cases` list.

    Returns:
        The cases, or why the result fails: `isError` is true, or the form is
        not the recorded one.
    """
    if not isinstance(result, dict):
        return "result is not an object"
    if result.get("isError"):
        return "tool result with isError true"
    structured = result.get("structuredContent")
    if not isinstance(result.get("content"), list) or not isinstance(structured, dict):
        return "result has not the form of the recorded answer"
    cases = structured.get("cases")
    if not isinstance(cases, list):
        return "result has not the form of the recorded answer"
    return cases


def read_answer(response: http.client.HTTPResponse) -> ToolAnswer | str:
    """Read an answer, with its headers read.

    Returns:
        The answer, or why it fails: the HTTP status, the JSON-RPC error, no
        response with the id of the request, or a result that `read_cases`
        refuses.
    """
    if response.status != 200:
        detail = f"HTTP {response.status}"
        if not 300 <= response.status < 400:
            detail += rpc_error(response.read())
        return detail
    found = find_response(response)
    if found is None:
        return "HTTP 200, no response with the id of the request"
    if "error" in found[0]:
        return f"HTTP 200, {describe(found[0]['error'])}"
    cases = read_cases(found[0]["result"])
    if isinstance(cases, str):
        return f"HTTP 200, {cases}"
    return ToolAnswer(cases, found[1])


def call_cases(
    limit: int,
    offset: int,
    *,
    context: ssl.SSLContext | None = None,
    deadline: float = DEADLINE,
) -> ToolAnswer:
    """Send one call of the `cases` tool, in the stateless mode.

    The request asks for JSON or an event stream, with a session id that it
    makes and no `initialize`. It follows no redirect. The whole call (the name
    lookup, the connection, the TLS handshake, the request and the read) runs
    in a worker thread, and this thread waits for it at most `deadline`. At
    the deadline, the sockets of the worker are shut down and closed, so that
    the worker ends, and a socket that the worker opens later is closed at
    once.

    Args:
        limit: The number of cases to ask for.
        offset: The number of cases to skip.
        context: The TLS context. Default: the system roots, with the
            certificate and the host name checked.
        deadline: Seconds for the whole call.

    Returns:
        The cases and the bytes read.

    Raises:
        UserError: A secret is unset, empty or holds a character that is not
            printable ASCII, or the address is not `https`, has no host, or
            cannot be parsed. No request is sent.
        OSError: The call failed (a connection or TLS error, the deadline, a
            status other than 200, a JSON-RPC `error`, a result with `isError`
            true or not in the recorded form, no response, or any
            other error in the worker). The text is fixed and holds none of
            the secrets, and the first error is hidden (`from None`), because
            it can hold the host.
    """
    url, key, parts, port = read_secrets()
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

    late = f"no complete answer within {deadline:g} s"
    sockets = Sockets()
    step = "connect"
    outcome: ToolAnswer | str

    def work() -> None:
        nonlocal step, outcome
        try:
            connection = connect(host, port, context, deadline, sockets.keep)
            step = "request"
            connection.request("POST", target, body, headers)
            response = connection.getresponse()
            step = "read"
            outcome = read_answer(response)
        except Exception as error:  # noqa: BLE001 - only a fixed text leaves
            failed = f"failed ({type(error).__name__})"
            outcome = late if isinstance(error, TimeoutError) else failed
        finally:
            sockets.close()

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(deadline)
    if worker.is_alive():
        sockets.close()
        detail = late
    elif isinstance(outcome, ToolAnswer):
        return outcome
    else:
        detail = outcome
    pattern = "|".join(
        re.escape(secret) for secret in sorted([key, url, host], key=len, reverse=True)
    )
    text = re.sub(
        pattern, MASK, f"euvsdisinfo cases, {step}: {detail}", flags=re.IGNORECASE
    )
    raise OSError(text[:TEXT_LIMIT]) from None


def case_day(timestamp: Any) -> date:
    """Turn the `date` of a case into its UTC day.

    The recorded answer gives Unix seconds. A wrong unit gives 1970 or a day far
    in the future, so a day before 1 January 2000 or after the UTC day of the run
    is refused.

    Args:
        timestamp: The `date` member of a case.

    Returns:
        The UTC day of the timestamp.

    Raises:
        UserError: The value is not an integer number of seconds, or its day is
            before 1 January 2000 or after the day of the run.
    """
    if isinstance(timestamp, bool) or not isinstance(timestamp, int):
        raise UserError(f"euvsdisinfo: date {timestamp!r} is not a Unix timestamp")
    try:
        day = datetime.fromtimestamp(timestamp, UTC).date()
    except (OverflowError, OSError, ValueError):
        raise UserError(f"euvsdisinfo: date {timestamp!r} is out of range") from None
    today = clock.utc_today().date()
    if not FIRST_DAY <= day <= today:
        raise UserError(
            f"euvsdisinfo: date {timestamp!r} is the day {day}, outside "
            f"{FIRST_DAY} to {today}"
        )
    return day


def country_codes(countries: Any) -> str:
    """Turn the `countries` of a case into alpha-2 codes joined by ";".

    A name is a standard country name (`pycountry`, by name only), or one of
    `COUNTRY_NAMES` (the titles of the case list that differ from the standard
    name, each with its codes).
    The names of `REGIONS` and `FORMER_STATES` give no code. The codes of a title
    take its place in the order of the case, and a code is never repeated.

    Args:
        countries: The `countries` member of a case: a list of objects with a
            `title`, or None or missing.

    Returns:
        The codes in the order of the case, with no repeat. Empty when the case
        names no country.

    Raises:
        UserError: `countries` is not a list, or a title is not text, or is not
            a region, a former state or a known country. The message names the
            value.
    """
    if countries is None:
        return ""
    if not isinstance(countries, list):
        raise UserError(f"euvsdisinfo: countries {countries!r} is not a list")
    codes: list[str] = []
    for country in countries:
        name = country.get("title") if isinstance(country, dict) else None
        if not isinstance(name, str):
            raise UserError(f"euvsdisinfo: unknown country {country!r}")
        if name in REGIONS or name in FORMER_STATES:
            continue
        found = COUNTRY_NAMES.get(name)
        if found is None:
            standard = country_code(name)
            if standard is None:
                raise UserError(f"euvsdisinfo: unknown country {country!r}")
            found = (standard,)
        for code in found:
            if code not in codes:
                codes.append(code)
    return ";".join(codes)


def case_row(case: Any) -> dict[str, str] | None:
    """Turn a case into a row of the table, or None before 1 January 2022.

    Args:
        case: A case as the server sent it.

    Returns:
        A row with `case_id`, `day` (YYYY-MM-DD), `countries_discussed`, `title`
        and `url`, or None when the case is dated before `START_DAY`.

    Raises:
        UserError: The case has no `id`, `date` or `url`, its date or one of its
            countries is refused, or its `url` is not an `https` address on
            `CASE_HOST`.
    """
    if not isinstance(case, dict):
        raise UserError("euvsdisinfo: a case is not an object")
    for field in ("id", "date", "url"):
        if case.get(field) in (None, ""):
            raise UserError(f"euvsdisinfo: a case has no {field}")
    day = case_day(case["date"])
    if day < START_DAY:
        return None
    url = case["url"]
    if (
        not isinstance(url, str)
        or not url.startswith("https://")
        or any(char.isspace() for char in url)
    ):
        raise UserError(f"euvsdisinfo: case {case['id']} has no plain https url")
    if urlsplit(url).netloc.lower() != CASE_HOST:
        raise UserError(f"euvsdisinfo: case {case['id']} has an url on another host")
    return {
        "case_id": str(case["id"]),
        "day": day.isoformat(),
        "countries_discussed": country_codes(case.get("countries")),
        "title": str(case.get("title") or "").strip(),
        "url": url,
    }


def page_name(offset: int) -> str:
    """The raw-store file name of the page that starts at `offset`."""
    return f"cases-{offset}.json"


def page_url(offset: int, suffix: str = "") -> str:
    """The payload URL of the page that starts at `offset`, with no server address."""
    return f"cases?limit={PAGE_SIZE}&offset={offset}{suffix}"


def stored_cases(body: bytes) -> list[Any]:
    """Take the cases from the stored body of a page.

    The body is the raw answer: a JSON message, or an event stream with the
    message on a `data:` line.

    Raises:
        UserError: The body holds no response in the recorded form.
    """
    for candidate in message_candidates(body):
        try:
            message = json.loads(candidate)
        except ValueError:
            continue
        if is_response(message) and "result" in message:
            cases = read_cases(message["result"])
            if isinstance(cases, list):
                return cases
    raise UserError(
        "euvsdisinfo: a stored page has not the form of the recorded answer"
    )


def newest_stored_day(store: Store) -> date | None:
    """The newest day of the cases in the stored pages, or None with no page."""
    latest = {line["name"]: line["path"] for line in store.payloads(SOURCE)}
    days = []
    for name, path in sorted(latest.items()):
        content = store.backend.read(path)
        if content is None:
            raise StoreError(f"Manifest points to a missing payload: {path}")
        days += [page_day(case) for case in stored_cases(content)]
    return max(days) if days else None


def page_day(case: Any) -> date:
    """The day of a case of a page."""
    return case_day(case.get("date") if isinstance(case, dict) else None)


def head_read(
    store: Store,
    fetch: Callable[[int, int], ToolAnswer] = call_cases,
) -> list[dict[str, Any]]:
    """Read the newest cases again and save the pages in one commit.

    Pages of `PAGE_SIZE` cases from offset 0, at most `MAX_HEAD_PAGES`, until a
    page holds a case dated before the cut-off: the newest stored day minus
    `HEAD_DAYS` days, or `START_DAY` with no case stored. An empty page ends
    the list. Each call runs in `downloading()`: a failed call saves no page. The
    cases are read in order until one is dated before the cut-off. A date among
    them that `case_day` refuses is raised after the call, with no download mark,
    and nothing is saved.

    Args:
        store: The raw store.
        fetch: Sends one call of the `cases` tool, with the signature of
            `call_cases` for `limit` and `offset`.

    Returns:
        The manifest line of each page saved.

    Raises:
        StoreError: The manifest points to a payload that is missing
            (`newest_stored_day`).
        OSError: A call failed (nothing is saved), or a case was stored before
            the run and the cap came before the cut-off (the pages are saved
            first, and the error has no download mark).
        UserError: A secret is unset, empty or malformed (`call_cases`; the
            error has the download mark), or a stored case, or a case read in
            order up to the first one dated before the cut-off, has a `date`
            that `case_day` refuses (no download mark), or a stored page has not
            the form of the recorded answer (`stored_cases`). Nothing is saved.
    """
    newest = newest_stored_day(store)
    cutoff = START_DAY if newest is None else newest - timedelta(days=HEAD_DAYS)
    payloads: list[Payload] = []
    reached = False
    for page in range(MAX_HEAD_PAGES):
        offset = page * PAGE_SIZE
        with downloading():
            answer = fetch(PAGE_SIZE, offset)
        payloads.append(
            Payload(SOURCE, page_name(offset), answer.body, page_url(offset), 200)
        )
        if not answer.cases or any(page_day(case) < cutoff for case in answer.cases):
            reached = True
            break
    lines = store.save_many(payloads)
    if newest is not None and not reached:
        raise OSError(HEAD_GAP)
    return lines


class FullPage(NamedTuple):
    """A page of a full read, as the manifest names it."""

    name: str
    path: str
    """The store path of the file: the earlier file when the page was identical to
    the stored one."""
    line: dict[str, Any]
    """The manifest line of the page."""


class FullRead(NamedTuple):
    """A complete full read."""

    start: pd.Timestamp
    pages: list[FullPage]
    """In the order of the manifest, so in page order."""


def full_read_pages(
    lines: list[dict[str, Any]],
) -> dict[str, tuple[bool, list[FullPage]]]:
    """Group the manifest lines of the pages of full reads by their start time.

    Returns:
        For each start time, whether a page holds the end mark, and its pages.
        A line of the head read names no start time and is left out.
    """
    reads: dict[str, tuple[bool, list[FullPage]]] = {}
    for line in lines:
        query = parse_qs(urlsplit(line["url"]).query)
        if "full_read" not in query:
            continue
        ended, pages = reads.setdefault(query["full_read"][0], (False, []))
        pages.append(FullPage(line["name"], line["path"], line))
        reads[query["full_read"][0]] = (ended or "end" in query, pages)
    return reads


def latest_full_read(store: Store) -> FullRead | None:
    """The newest complete full read in the manifest, or None.

    Reads every manifest line, not only the stored payloads: a page identical to
    the stored one adds a line with `stored` false and the path of the earlier
    file. A full read with no end page is incomplete and is ignored.

    Raises:
        UserError: A start time in the manifest is not a time.
    """
    complete = [
        (start, pages)
        for start, (ended, pages) in full_read_pages(store.manifest(SOURCE)).items()
        if ended
    ]
    if not complete:
        return None
    try:
        starts = [(pd.Timestamp(start), pages) for start, pages in complete]
    except ValueError:
        raise UserError(
            "euvsdisinfo: a full read has a start time that is no time"
        ) from None
    start, pages = max(starts, key=lambda read: read[0])
    return FullRead(start, pages)


def full_read(
    store: Store,
    fetch: Callable[[int, int], ToolAnswer],
    start: pd.Timestamp,
) -> list[dict[str, Any]]:
    """Read every page from offset 0 and save them in saves of `SAVE_PAGES` pages.

    The read ends at a page whose last case is dated before `START_DAY`, or that
    holds fewer than `PAGE_SIZE` cases. It stops at `MAX_FULL_PAGES` pages, or when
    `FULL_BUDGET` has passed since `start`: no call starts after that. Each page
    names `start` in its URL, and the end page adds an end mark.

    Args:
        store: The raw store.
        fetch: Sends one call of the `cases` tool, with the signature of
            `call_cases` for `limit` and `offset`.
        start: The time of the start of the read.

    Returns:
        The manifest line of each page saved.

    Raises:
        OSError: A call failed at the first page (nothing is saved, and the error
            has the download mark), or the read is incomplete: a later call
            failed, or the cap or the budget came first. The pages read are saved
            first, and the error has no download mark.
        UserError: A secret is unset, empty or malformed (`call_cases`; the
            error has the download mark), or the `date` of the last case of a
            full page is refused by `case_day`. The pages of earlier saves stay
            stored, the pages not yet saved are not, and a refused date has no
            download mark. The other dates are not read here: a later head read
            and the mapping (#488) at the rebuild refuse them.
    """
    mark = f"&full_read={utc_text(start)}"
    pending: list[Payload] = []
    lines: list[dict[str, Any]] = []
    gap: str | None = FULL_CAP
    for page in range(MAX_FULL_PAGES):
        if clock.utc_now() - start >= FULL_BUDGET:
            gap = FULL_TIME
            break
        offset = page * PAGE_SIZE
        try:
            with downloading():
                answer = fetch(PAGE_SIZE, offset)
        except OSError as error:
            if not page:
                raise
            gap = f"euvsdisinfo: the full read stopped at page {page + 1}: {error}"
            break
        ended = len(answer.cases) < PAGE_SIZE or page_day(answer.cases[-1]) < START_DAY
        url = page_url(offset, mark + ("&end=1" if ended else ""))
        pending.append(Payload(SOURCE, page_name(offset), answer.body, url, 200))
        if ended:
            gap = None
        if ended or len(pending) == SAVE_PAGES:
            lines += store.save_many(pending)
            pending = []
        if ended:
            break
    if pending:
        lines += store.save_many(pending)
    if gap:
        raise OSError(gap)
    return lines


def fetch_pages(
    store: Store,
    fetch: Callable[[int, int], ToolAnswer] = call_cases,
) -> list[dict[str, Any]]:
    """Read the cases into the raw store: a full read, or else the head read.

    The run does a full read when no complete full read is stored, or when the
    newest one started `FULL_INTERVAL` ago or more.

    Returns:
        The manifest line of each page saved.

    Raises:
        OSError: See `full_read` and `head_read`.
        UserError: See `full_read` and `head_read`, or a start time in the
            manifest is not a time (`latest_full_read`).
    """
    now = clock.utc_now()
    latest = latest_full_read(store)
    if latest is None or now - latest.start >= FULL_INTERVAL:
        return full_read(store, fetch, now)
    return head_read(store, fetch)


class ReadPage(NamedTuple):
    """A stored page that `table_cases` read."""

    line: dict[str, Any]
    """Its manifest line: `fetched_at`, `name`, `path`, `url`, `sha256`."""
    content: bytes
    """The stored file, as the store gave it."""


class TableCases(NamedTuple):
    """The cases of the table, with the pages that they come from."""

    rows: list[dict[str, str]]
    """One row per case id that has one, as `case_row` gives it, in the order of
    the first page that held the id, oldest page first."""
    pages: list[ReadPage]
    """The pages read, oldest `fetched_at` first (manifest order for equal times)."""


def table_cases(store: Store) -> TableCases:
    """Choose the cases of the table from the stored pages.

    With a complete full read (`latest_full_read`), the pages are its pages, read
    at the paths that it gives (a page identical to an earlier one is read at the
    earlier file), and every page stored after its start: a stored version whose
    `fetched_at` is not before the start, chosen from all versions
    (`store.payloads`), not from the newest of each name. With none, every stored
    version of each page. The pages are read in manifest order after a stable
    sort by `fetched_at`, so for one id the newest version wins. Only the winning
    version of an id goes through `case_row`: an older version that the mapping
    refuses raises nothing, and an id whose newest version is dated before
    `START_DAY` has no row.

    Args:
        store: The raw store.

    Returns:
        The rows of the table, and the pages read with their manifest lines and
        bytes, so that `write_months` can build the lineage record (`records.lineage`
        takes the bytes of one page per name) with no second read of the payload
        files.
        Both are empty with no page. The return does not tell when a day first
        came: after a later full read, `pages` no longer holds the page that first
        held it.

    Raises:
        StoreError: A manifest line points to a missing payload.
        UserError: `latest_full_read`, `stored_cases` or `case_row` refuses its
            input; `case_row` sees only the winning version of each id.
    """
    found = latest_full_read(store)
    lines = store.manifest(SOURCE)
    if found is None:
        lines = [line for line in lines if line["stored"]]
    else:
        in_full = [page.line for page in found.pages]
        lines = [
            line
            for line in lines
            if line in in_full
            or (line["stored"] and pd.Timestamp(line["fetched_at"]) >= found.start)
        ]
    lines = sorted(lines, key=lambda line: pd.Timestamp(line["fetched_at"]))
    newest: dict[Any, Any] = {}
    pages = []
    for line in lines:
        content = store.backend.read(line["path"])
        if content is None:
            raise StoreError(f"Manifest points to a missing payload: {line['path']}")
        for case in stored_cases(content):
            usable = isinstance(case, dict) and case.get("id") not in (None, "")
            newest[str(case["id"]) if usable else object()] = case
        pages.append(ReadPage(line, content))
    rows = [row for row in map(case_row, newest.values()) if row]
    return TableCases(rows, pages)


def month_path(month: str) -> str:
    """Path of the month file of the table in the clean store, month as `YYYY-MM`."""
    return f"clean/{SOURCE}/{month}.parquet"


def month_files(rows: list[dict[str, str]], months: set[str]) -> dict[str, bytes]:
    """Encode the rows as one parquet file per calendar month of `day`.

    Args:
        rows: The rows of the table, as `case_row` gives them.
        months: Months that get a file also when no row falls in them.

    Returns:
        The bytes of each month file, by month (`YYYY-MM`), oldest first. The rows
        of a file are sorted by day and case id, so the same rows give the same
        bytes. Each file has the types of `MONTH_SCHEMA`.
    """
    by_month: dict[str, list[dict[str, Any]]] = {month: [] for month in months}
    for row in sorted(rows, key=lambda row: (row["day"], row["case_id"])):
        by_month.setdefault(row["day"][:7], []).append(
            {**row, "day": date.fromisoformat(row["day"])}
        )
    files = {}
    for month, month_rows in sorted(by_month.items()):
        content = io.BytesIO()
        pq.write_table(pa.Table.from_pylist(month_rows, schema=MONTH_SCHEMA), content)
        files[month] = content.getvalue()
    return files


def stored_months(store: Store) -> list[str]:
    """The months that have a month file in the clean store, oldest first, as `YYYY-MM`."""
    prefix = f"clean/{SOURCE}"
    return sorted(
        name.removesuffix(".parquet")
        for name in store.backend.children(prefix)
        if name.endswith(".parquet")
    )


def stored_days(store: Store) -> list[date]:
    """The days of the month files in the clean store, oldest first.

    It reads the month files, not the pages, so a case that the mapping refuses
    does not stop the quality check.
    """
    days = table_days(store)
    return [] if days is None else sorted(set(days["day"]))


def table_days(store: Store) -> pd.DataFrame | None:
    """The `day` column of the month files in the clean store, None when none exists."""
    columns = []
    for month in stored_months(store):
        content = store.backend.read(month_path(month))
        if content is not None:
            columns.append(pd.read_parquet(io.BytesIO(content), columns=["day"]))
    return pd.concat(columns, ignore_index=True) if columns else None


def has_table(store: Store) -> bool:
    """Whether the clean store holds a month file of the table."""
    return bool(stored_months(store))


def new_day_stored_at(store: Store) -> pd.Timestamp | None:
    """Time of the first save that held a case of the newest day of the table.

    The newest day D is the last of `stored_days`; with no day, None. It reads the
    stored versions (`store.payloads`) fetched on or after D, in fetch-time order,
    and gives the time of the first that holds a case of D: a case is published
    after its day, so an earlier save cannot hold it, and the scan is bounded by
    the time since D, not by the history. When no save of that window holds D, it
    reads every stored version. It reads the stored versions, not only the pages
    of the table: a later full read, which stores no new file for an identical
    page, keeps the earlier time. A case whose date `case_day` refuses is not
    counted: the table refuses it when it is the newest version of its id.

    Raises:
        StoreError: A manifest line points to a missing payload.
        UserError: A stored page has not the form of the recorded answer.
    """
    days = stored_days(store)
    if not days:
        return None
    newest = days[-1]
    lines = store.payloads(SOURCE)
    window = [
        line for line in lines if pd.Timestamp(line["fetched_at"]).date() >= newest
    ]
    for chosen in (window, lines):
        for line in sorted(chosen, key=lambda line: pd.Timestamp(line["fetched_at"])):
            if newest in page_days(store, line):
                return pd.Timestamp(line["fetched_at"])
    return None


def page_days(store: Store, line: dict[str, Any]) -> set[date]:
    """The days of the cases of one stored page, left out those that `case_day` refuses."""
    content = store.backend.read(line["path"])
    if content is None:
        raise StoreError(f"Manifest points to a missing payload: {line['path']}")
    found = set()
    for case in stored_cases(content):
        try:
            found.add(page_day(case))
        except UserError:
            continue
    return found


def write_months(store: Store) -> list[str]:
    """Write the month files of the table and the lineage record, with no request.

    Only the month files whose bytes differ from the stored ones are written,
    which covers pages saved by an earlier run that stopped before this write. A
    month that has a stored file and no row any more gets a file with no row. Each
    commit holds the record (`layout.lineage_path`) and at most
    `MAX_FILES_PER_COMMIT - 1` month files. The record goes alone when only it changed (compared without
    `code_commit`), which is the case of a run whose pages are all identical to the
    stored ones: `downloaded_at` moves. The record lists the newest version of each
    page that the table reads.

    Args:
        store: The raw store, which holds the clean store.

    Returns:
        The month file paths written, sorted.

    Raises:
        StoreError: A manifest line points to a missing payload.
        UserError: `table_cases` or `lineage` refuses its input. Nothing is
            written.
    """
    table = table_cases(store)
    built = month_files(table.rows, set(stored_months(store)))
    changed = {
        month_path(month): content
        for month, content in built.items()
        if store.backend.read(month_path(month)) != content
    }
    pages = {page.line["name"]: page.content for page in table.pages}
    record = lineage(SOURCE, pages, store, len(table.rows), updated_by_source=None)
    encoded = {lineage_path(SOURCE): encode_lineage(record)}
    paths = sorted(changed)
    size = MAX_FILES_PER_COMMIT - 1
    for start in range(0, len(paths), size):
        batch = paths[start : start + size]
        store.backend.commit(
            {**{path: changed[path] for path in batch}, **encoded},
            f"clean: {SOURCE} table, {len(batch)} month file(s)",
        )
    if not paths and without_commit(read_lineage(SOURCE, store)) != without_commit(
        record
    ):
        store.backend.commit(encoded, f"clean: {SOURCE} lineage record")
    logger.info("euvsdisinfo: %d month file(s) written", len(paths))
    return paths


def ingest_cases(
    store: Store, fetch: Callable[[int, int], ToolAnswer] | None = None
) -> None:
    """The ingest of this source: read the cases, then write the month files.

    Nothing is written to the clean store when the read fails, so the table keeps
    its last data. The pages that an incomplete read saved stay stored.

    Raises:
        OSError: See `fetch_pages`.
        UserError: See `fetch_pages` and `write_months`.
        StoreError: See `write_months`.
    """
    fetch_pages(store, fetch or call_cases)
    write_months(store)


def rebuild_months(store: Store) -> bool:
    """Write the month files again from the stored pages, with no request.

    Returns:
        False when the raw store holds no page, true otherwise.
    """
    if not store.payloads(SOURCE):
        return False
    write_months(store)
    return True


class EUvsDisinfo(ContextSource):
    """The cases of EUvsDisinfo, as a context table of one row per case."""

    key = SOURCE
    table = TABLE
    columns = COLUMNS
    holds = translatable("Cases that EUvsDisinfo records as disinformation, by day")
    max_new_day_age_days = 14

    @override
    def ingest(self, store: Store) -> None:
        """Read the cases, then write the month files (see `ingest_cases`)."""
        ingest_cases(store)

    @override
    def rebuild(self, store: Store) -> bool:
        """Write the month files again from the stored pages (see `rebuild_months`)."""
        return rebuild_months(store)

    @override
    def has_table(self, store: Store) -> bool:
        """Whether the clean store holds a month file (see the function `has_table`)."""
        return has_table(store)

    @override
    def stored_months(self, store: Store) -> list[str]:
        """The months that have a month file (see the function `stored_months`)."""
        return stored_months(store)

    @override
    def read_month(self, store: Store, month: str) -> bytes | None:
        """Read the month file of the clean store (see `month_path`)."""
        return store.backend.read(month_path(month))

    @override
    def table_days(self, store: Store) -> pd.DataFrame | None:
        """The `day` column of the month files (see the function `table_days`)."""
        return table_days(store)

    @override
    def stored_days(self, store: Store) -> list[date]:
        """The days of the cases of the table (see the function `stored_days`)."""
        return stored_days(store)

    @override
    def new_day_stored_at(self, store: Store) -> pd.Timestamp | None:
        """Time of the first save that held the newest day (see the function)."""
        return new_day_stored_at(store)


ADAPTER = EUvsDisinfo()
