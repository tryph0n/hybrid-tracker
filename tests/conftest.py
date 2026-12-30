"""Shared paths, recorded payloads and an isolated data directory for the tests."""

import atexit
import collections
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import warnings
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import create_autospec

HUB_CACHE = tempfile.mkdtemp(prefix="hub-cache-")
atexit.register(shutil.rmtree, HUB_CACHE, ignore_errors=True)
# huggingface_hub reads this variable when it is first imported, so it must be
# set before any import below.
os.environ["HF_HUB_CACHE"] = HUB_CACHE

import brotli
import openpyxl
import pandas as pd
import pytest
from babel.messages.catalog import Catalog
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from stanford_helpers import FIXTURE

from app import cache
from tracker import http as shared_http
from tracker.display import hub, i18n, site
from tracker.schema import read_csv
from tracker.sources import SOURCES, cedb, eodi, eurepoc, euvsdisinfo, leiden

REAL_LOCALES = i18n.LOCALES

EVENT_SOURCES = {
    name: source for name, source in SOURCES.items() if source.table == "events"
}

OPEN_SOURCES = {
    name: source for name, source in EVENT_SOURCES.items() if source.family == "open"
}

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
APP = ROOT / "src" / "streamlit_app.py"
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
LEIDEN_LINK = "https://example.org/report"
REVISION = "4a22c978a3094102a3487dab5cdbdb4c52d6600d"
REVISION_DATE = "2026-11-26"


def docs_anchors(page: str) -> set[str]:
    """The anchors of the headings of a docs page, down to the level that docs/conf.py links.

    Args:
        page: The path of the page under `docs/`, with no suffix.
    """
    text = (ROOT / "docs" / f"{page}.md").read_text(encoding="utf-8")
    headings = re.findall(r"^#{2,3} (.+)$", text, re.MULTILINE)
    return {heading.strip().lower().replace(" ", "-") for heading in headings}


def register_sections() -> dict[str, str]:
    """The Markdown text of each section of the register of the sources, by its heading."""
    text = (ROOT / "docs" / "sources.md").read_text(encoding="utf-8")
    sections = [section.partition("\n") for section in text.split("\n## ")[1:]]
    return {heading: body for heading, _, body in sections}


def register_tables() -> dict[str, list[dict[str, str]]]:
    """The tables of the register of the sources, `docs/sources.md`.

    Returns:
        For each section, by its heading, the rows of its table: the Markdown text of
        each cell by the header of its column.
    """
    tables = {}
    for heading, body in register_sections().items():
        lines = [line for line in body.splitlines() if line.startswith("|")]
        header, _, *rows = [line.strip("| ").split(" | ") for line in lines]
        tables[heading] = [dict(zip(header, row, strict=True)) for row in rows]
    return tables


def build_from(events, tmp_path, date=REVISION_DATE):
    """Build the site from these events, as read at a commit of this date, and return the site folder."""
    out = tmp_path / "site"
    site.build_site(hub.Published(events, REVISION, date, from_snapshot=False), out)
    return out


DATA_DIR = FIXTURES / "events"

SOCKET_WARNING = "A test tried to use socket"


@pytest.fixture(autouse=True)
def no_euvsdisinfo_server(request, monkeypatch):
    """Answer each call of the EUvsDisinfo client with a page of no case.

    A run of `ingest live` with the registry calls this client. With no secret and
    no server, the call fails, and the failure goes to the run summary. The tests of
    the client and of the source (`test_euvsdisinfo_*`) set their own.
    """
    if request.module.__name__.startswith("test_euvsdisinfo"):
        return
    result = {"content": [], "structuredContent": {"cases": []}}
    page = json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()
    fake = create_autospec(
        euvsdisinfo.call_cases, return_value=euvsdisinfo.ToolAnswer([], page)
    )
    monkeypatch.setattr(euvsdisinfo, "call_cases", fake)


@pytest.fixture(autouse=True)
def no_listed_eurepoc_starts(tmp_path_factory, monkeypatch):
    """The recorded EuRepoC samples hold none of the incidents of the real list."""
    empty = tmp_path_factory.mktemp("eurepoc_starts") / "eurepoc_starts.csv"
    empty.write_text(",".join(eurepoc.STARTS_HEADER) + "\n", encoding="utf-8")
    monkeypatch.setattr(eurepoc.ADAPTER, "starts_path", empty)


@pytest.fixture
def language():
    """Returns a function that sets the language through the public provider hook.

    The provider goes back to its default after the test.
    """
    current = {"value": "en"}
    i18n.set_language_provider(lambda: current["value"])

    def set_language(value):
        current["value"] = value

    yield set_language
    i18n.set_language_provider(lambda: i18n.DEFAULT_LANGUAGE)


def compile_catalogue(po_file, target):
    """Compile a .po file to `<target>/<lang>/LC_MESSAGES/messages.mo`, as `pybabel compile` does.

    A fuzzy entry and an entry with an empty text are left out.
    """
    with po_file.open("rb") as file:
        catalog = read_po(file)
    folder = target / po_file.parts[-3] / "LC_MESSAGES"
    folder.mkdir(parents=True)
    with (folder / "messages.mo").open("wb") as file:
        write_mo(file, catalog)


@pytest.fixture(autouse=True)
def template_only_locales(tmp_path_factory, monkeypatch):
    """Point the app catalogues at a folder with the template and no compiled French.

    A local run has no compiled French catalogue, or the one of an old compile,
    while CI compiles the real one before the tests. A test gives the same result
    in both with this folder. A test of the real French uses `real_french_catalogue`.
    """
    folder = tmp_path_factory.mktemp("locales")
    shutil.copy(REAL_LOCALES / "messages.pot", folder)
    monkeypatch.setattr(i18n, "LOCALES", folder)


@pytest.fixture
def real_french_catalogue(tmp_path, monkeypatch):
    """The committed French catalogue, compiled into a temporary folder for the test."""
    po_file = REAL_LOCALES / "fr" / "LC_MESSAGES" / "messages.po"
    if not po_file.exists():
        pytest.skip("the French catalogue is not committed yet")
    target = tmp_path / "real_locales"
    compile_catalogue(po_file, target)
    monkeypatch.setattr(i18n, "LOCALES", target)
    return target


@pytest.fixture
def labels_catalogue(tmp_path, monkeypatch):
    """A French catalogue of a few labels and figure texts, compiled to a .mo file.

    The core reads it from a temporary locale folder. The French words are not
    those of the real catalogue.
    """
    catalog = Catalog(locale="fr")
    catalog.add("Air", "Aerien")
    catalog.add("Espionage", "Espionnage")
    catalog.add("Incidents", "Signalements")
    folder = tmp_path / "fr" / "LC_MESSAGES"
    folder.mkdir(parents=True)
    with (folder / "messages.mo").open("wb") as file:
        write_mo(file, catalog)
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    return tmp_path


FRENCH_MARK = "[fr] "


@pytest.fixture
def marked_french_catalogue(tmp_path, monkeypatch):
    """A French catalogue of every message of the app template, each marked "[fr] ".

    The core reads it from a temporary locale folder. A text that went through
    gettext in French starts with the mark, and a plural message has the forms of
    the French rule (0 and 1 take the singular, so 2 takes the plural).
    """
    with (REAL_LOCALES / "messages.pot").open("rb") as file:
        template = read_po(file)
    catalog = Catalog(locale="fr")
    for message in template:
        if not message.id:
            continue
        if isinstance(message.id, tuple):
            singular, plural = message.id
            string = (FRENCH_MARK + singular,) + (FRENCH_MARK + plural,) * (
                catalog.num_plurals - 1
            )
        else:
            string = FRENCH_MARK + message.id
        catalog.add(message.id, string, context=message.context)
    folder = tmp_path / "fr" / "LC_MESSAGES"
    folder.mkdir(parents=True)
    with (folder / "messages.mo").open("wb") as file:
        write_mo(file, catalog)
    monkeypatch.setattr(i18n, "LOCALES", tmp_path)
    return tmp_path


def pytest_collection_modifyitems(items):
    """Mark each test that uses `real_french_catalogue` with `real_french`.

    `-m "not real_french"` then leaves these tests out, with no list of names
    to keep, and a plain run still runs them.
    """
    for item in items:
        if "real_french_catalogue" in item.fixturenames:
            item.add_marker(pytest.mark.real_french)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item):
    return (yield from fail_on_blocked_socket("setup"))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    return (yield from fail_on_blocked_socket("call"))


def fail_on_blocked_socket(phase: str):
    """Fail the test when a network call was blocked, even if the code caught it.

    pytest-socket warns each time it blocks a call, so the warnings of the phase
    show a call that the code under test swallowed.
    """
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = yield
    blocked = [str(w.message) for w in caught if SOCKET_WARNING in str(w.message)]
    if blocked:
        pytest.fail(
            f"{len(blocked)} blocked network call(s) in {phase}: fake the call "
            f"in the test or its fixtures. First: {blocked[0]}",
            pytrace=False,
        )
    return result


def workbook_bytes(raw: pd.DataFrame, links: dict[int, str] | None = None) -> bytes:
    """Write `raw` as the bytes of an xlsx file, as the Leiden payload is.

    Cells that look like a date become real dates. `links` maps a row position
    to the hyperlink target of its "What" cell.
    """
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "EventData"
    sheet.append(list(raw.columns))
    for position, row in enumerate(raw.itertuples(index=False)):
        sheet.append(
            [
                datetime.strptime(cell, "%Y-%m-%d")
                if isinstance(cell, str) and DATE.fullmatch(cell)
                else None
                if pd.isna(cell)
                else cell
                for cell in row
            ]
        )
        if links and position in links:
            sheet.cell(
                row=position + 2, column=raw.columns.get_loc("What") + 1
            ).hyperlink = links[position]
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


CEDB_ROWS = [
    {
        "slug": "FIXTUREAAAAAAA01",
        "event_date": datetime(2023, 5, 17),
        "actor": "Undetermined",
        "actor_type": "Hacktivist",
        "organization": "Ministry example",
        "industry": "Government",
        "event_type": "Disruptive",
        "event_subtype": "Denial of Service",
        "description": "Sites of a ministry were unreachable for a day",
        "source_url": "https://example.org/cedb-a",
        "country": "Poland",
        "country_iso3": "POL",
        "actor_country_iso3": "Undetermined",
    },
    {
        "slug": "FIXTUREAAAAAAA02",
        "event_date": datetime(2024, 2, 10),
        "actor": "SVR (COZYBEAR)",
        "actor_type": "Nation-State",
        "organization": "Operator example",
        "industry": "Telecommunications",
        "event_type": "Exploitive",
        "event_subtype": "Exploitation of Application Server",
        "description": "A telecom operator lost data",
        "source_url": "https://example.org/cedb-b; https://example.org/cedb-c",
        "country": "Germany",
        "country_iso3": "DEU",
        "actor_country_iso3": "RUS",
    },
    {
        "slug": "FIXTUREAAAAAAA03",
        "event_date": datetime(2025, 1, 5),
        "actor": "NA",
        "actor_type": "Hacktivist",
        "organization": "Agency example",
        "industry": "Undetermined",
        "event_type": "Mixed",
        "event_subtype": "Defacement",
        "description": "Pages of an agency were changed",
        "source_url": "NA",
        "country": "European Union",
        "country_iso3": "Undetermined",
        "actor_country_iso3": "Undetermined",
    },
]
"""Rows of the recorded CEDB workbook. Other cells hold `NA`, as the source does."""


def cedb_workbook() -> bytes:
    """The bytes of a small CEDB workbook with the rows of `CEDB_ROWS`."""
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = cedb.SHEET
    names = sorted(cedb.SOURCE_COLUMNS)
    sheet.append(names)
    for row in CEDB_ROWS:
        sheet.append([row.get(name, "NA") for name in names])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def recorded_payloads(name: str) -> dict[str, bytes]:
    """The recorded upstream files of a source, by payload name."""
    if name == "eodi":
        return {
            "incidentes.csv": (FIXTURES / "eodi_incidentes.csv").read_bytes(),
            "incidentes_sin_ubicacion.json": (
                FIXTURES / "eodi_sin_ubicacion.json"
            ).read_bytes(),
        }
    if name == "leiden":
        raw = pd.read_csv(FIXTURES / "leiden_eventdata.csv")
        return {
            "eventdata.xlsx": workbook_bytes(raw, {1: LEIDEN_LINK}),
            leiden.VERSION_NAME: (
                FIXTURES / "leiden_dataverse_version.json"
            ).read_bytes(),
        }
    if name == "eurepoc":
        return {
            eurepoc.GLOBAL_NAME: (FIXTURES / "eurepoc_global_dataset.csv").read_bytes(),
            eurepoc.ATTRIBUTION_NAME: (
                FIXTURES / "eurepoc_attribution_dataset.csv"
            ).read_bytes(),
            eurepoc.RECORD_NAME: (FIXTURES / "eurepoc_record.json").read_bytes(),
        }
    if name == "cedb":
        return {cedb.WORKBOOK_NAME: cedb_workbook()}
    raise KeyError(name)


def recorded_answers(name: str) -> dict[str, bytes]:
    """Every answer that `extract` of an event source asks for, by URL.

    The files are the recorded ones. The EuRepoC record holds the md5 of these
    files, not of the real Zenodo files, else the md5 check would stop the run.
    """
    files = recorded_payloads(name)
    if name == "eodi":
        return {
            eodi.LOCATED_URL: files[eodi.LOCATED_NAME],
            eodi.UNLOCATED_URL: files[eodi.UNLOCATED_NAME],
        }
    if name == "leiden":
        listing = (FIXTURES / "leiden_dataverse_files.json").read_bytes()
        file_id = leiden.spreadsheet_id(json.loads(listing))
        return {
            leiden.VERSION_URL: files[leiden.VERSION_NAME],
            leiden.FILES_URL: listing,
            leiden.FILE_URL.format(id=file_id): files["eventdata.xlsx"],
        }
    if name == "eurepoc":
        record = json.loads(files[eurepoc.RECORD_NAME])
        answers = {
            record["links"]["latest"]: json.dumps({"id": eurepoc.RECORD_ID}).encode(),
            eurepoc.SEARCH_URL: (FIXTURES / "eurepoc_search.json").read_bytes(),
        }
        for file_name, entry in eurepoc.select_files(record).items():
            entry["checksum"] = "md5:" + hashlib.md5(files[file_name]).hexdigest()
            url = eurepoc.FILE_URL.format(
                record=eurepoc.RECORD_ID, name=urllib.parse.quote(entry["key"])
            )
            answers[url] = files[file_name]
        answers[eurepoc.RECORD_URL] = json.dumps(record).encode()
        return answers
    if name == "cedb":
        page = (FIXTURES / "cedb_page.html").read_text()
        return {
            cedb.PAGE_URL: page.encode(),
            cedb.workbook_url(page): files[cedb.WORKBOOK_NAME],
        }
    raise KeyError(name)


@pytest.fixture
def serve_http(monkeypatch):
    """Replace `tracker.http.get` by a fake that serves a mapping of URLs.

    The fake is made from the real function, so a call that does not match its
    signature fails. A value is the bytes (status 200) or a pair of bytes and
    status. A URL that is not in the mapping makes the fake raise. The call
    returns the fake, so a test can read the calls it received.
    """

    def serve(answers: dict[str, bytes | tuple[bytes, int]]):
        def fake(url, *, timeout=shared_http.TIMEOUT):
            if url not in answers:
                raise AssertionError(f"request to a URL that is not served: {url}")
            served = answers[url]
            if isinstance(served, bytes):
                return shared_http.Answer(served, 200)
            return shared_http.Answer(*served)

        mock = create_autospec(shared_http.get, side_effect=fake)
        monkeypatch.setattr(shared_http, "get", mock)
        return mock

    return serve


def events_path(name: str) -> Path:
    """Path of the sample CSV file of one source, in the current data directory."""
    return DATA_DIR / f"{name}.csv"


def read_events(name: str) -> pd.DataFrame:
    """The sample events of one source, in the stored format."""
    return read_csv(events_path(name))


def read_all_events() -> pd.DataFrame:
    """The sample events of the open sources as one frame, as the app reads them."""
    return pd.concat([read_events(name) for name in OPEN_SOURCES], ignore_index=True)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Point the sample helpers at an empty temporary data directory."""
    monkeypatch.setattr(sys.modules[__name__], "DATA_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def sample_data_dir(data_dir):
    """Data directory holding the small stored-format samples of each source."""
    for path in (FIXTURES / "events").glob("*.csv"):
        shutil.copy(path, data_dir / path.name)
    return data_dir


GEONAMES_PLACES = [
    {"id": 1, "name": "Arna", "country": "NO", "lat": "60.42", "lon": "5.46"},
    {"id": 2, "name": "Kirkenes", "country": "NO", "lat": "69.73", "lon": "30.05"},
]


def geonames_archive(places: list[dict[str, str | int]] | None = None) -> bytes:
    """The bytes of a small `cities500.zip`, one tab-separated line per place.

    Each place is a dict with `id`, `name`, `country`, `lat`, `lon` and
    optionally `ascii`, `alternates`, `code` (default `PPL`) and `population`.
    The file has 19 fields and no header, as GeoNames serves it.
    """
    lines = []
    for place in GEONAMES_PLACES if places is None else places:
        fields = [""] * 19
        fields[0] = str(place["id"])
        fields[1] = str(place["name"])
        fields[2] = str(place.get("ascii", place["name"]))
        fields[3] = str(place.get("alternates", ""))
        fields[4] = str(place["lat"])
        fields[5] = str(place["lon"])
        fields[6] = "P"
        fields[7] = str(place.get("code", "PPL"))
        fields[8] = str(place["country"])
        fields[14] = str(place.get("population", 1000))
        lines.append("\t".join(fields))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        entry = zipfile.ZipInfo("cities500.txt", date_time=(2020, 1, 1, 0, 0, 0))
        archive.writestr(entry, "\n".join(lines) + "\n")
    return buffer.getvalue()


def missing_quality_table(commit):
    """Fake of `hub.fetch_quality` for a revision with no quality table."""
    raise FileNotFoundError("quality.parquet")


def missing_layer_table(commit):
    """Fake of `hub.fetch_layer` for a revision with no layer file."""
    raise FileNotFoundError("gnss_layer.parquet")


def missing_actors_table(commit):
    """Fake of `hub.fetch_actors` for a revision with no table of the groups."""
    raise FileNotFoundError("threat_actors.parquet")


def set_hub_fakes(patch, fetch):
    """Set the Hub fakes of a page run: the events read, no other table, no month file.

    Args:
        patch: A `pytest.MonkeyPatch`.
        fetch: The fake of `hub.fetch`.
    """
    patch.setattr(hub, "fetch", fetch)
    patch.setattr(hub, "fetch_quality", missing_quality_table)
    patch.setattr(hub, "fetch_actors", missing_actors_table)
    patch.setattr(hub, "fetch_layer", missing_layer_table)
    patch.setattr(hub, "fetch_month_ends", lambda commit, folder: {})


@pytest.fixture(autouse=True)
def no_layer(monkeypatch):
    """No test reads the GNSS layer from the Hub unless it sets one."""
    monkeypatch.setattr(hub, "fetch_layer", missing_layer_table)


@pytest.fixture
def utc_plus_14():
    """A machine zone of UTC+14, so that a time with no zone is not read as UTC."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TZ", "Pacific/Kiritimati")
        time.tzset()
        yield
    time.tzset()


@pytest.fixture
def hub_fetches(tmp_path, monkeypatch):
    """Serve the Hub read from the sample CSV files of the data directory.

    Each call writes the current rows as a Parquet file, so a test that edits the
    CSV files before the run still sees its edit. The Hub has no month file at
    `REVISION`, so the month read gives nothing. The value is the list of the
    revisions asked for.
    """
    fetches = []

    def fake_fetch(revision):
        fetches.append(revision)
        path = tmp_path.parent / f"{tmp_path.name}-published.parquet"
        read_all_events().to_parquet(path)
        return path, REVISION, REVISION_DATE

    set_hub_fakes(monkeypatch, fake_fetch)
    return fetches


@pytest.fixture(scope="session")
def tls_certificate(tmp_path_factory):
    """The certificate and key of the local HTTPS server, made once per session."""
    folder = tmp_path_factory.mktemp("tls")
    cert = folder / "server.pem"
    key = folder / "server.key"
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(key), "-out", str(cert), "-days", "1",
            "-subj", "/CN=localhost",
            "-addext", "subjectAltName=DNS:localhost",
            "-addext", "basicConstraints=critical,CA:TRUE",
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    return cert, key


@pytest.fixture
def tls_server(tls_certificate):
    """A local HTTPS server with a throwaway certificate, serving the fixture in brotli."""
    cert, key = tls_certificate
    seen: list[str] = []
    connections: list[str] = []
    answer: dict = {"status": 200, "files": None, "paths": []}

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            connections.append(self.client_address[0])
            super().setup()

        def do_GET(self):
            seen.append(self.headers["Accept-Encoding"])
            answer["paths"].append(self.path)
            status = answer["status"]
            content = FIXTURE
            if answer["files"] is not None:
                content = answer["files"].get(self.path)
                status = 200 if content is not None else 404
            body = brotli.compress(content or b"")
            self.send_response(status)
            self.send_header("Content-Encoding", "br")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    yield server.server_address[1], cert, seen, connections, answer
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture
def derived_runs(monkeypatch):
    """The arguments of each run of the values that a page derives from its tables.

    The cached wrappers of `app.cache` call these names of that module, so the
    spies replace them there: a run is a cache miss.
    """
    runs = collections.defaultdict(list)

    def counted(name):
        function = getattr(cache, name)

        def count(*args, **kwargs):
            runs[name].append(args[1:])
            return function(*args, **kwargs)

        return count

    for name in [
        "state_panels",
        "no_state_named",
        "state_level",
        "top_states",
        "coordinate_coverage",
        "where_split",
        "places",
    ]:
        monkeypatch.setattr(cache, name, counted(name))
    return runs
