"""The Stanford fetch: TLS check, brotli payloads and the raw store."""

import functools
import hashlib
import http.client
import ssl
from datetime import date, timedelta
from unittest.mock import create_autospec

import brotli
import pandas as pd
import pytest
from conftest import recorded_payloads
from stanford_helpers import (
    DAY,
    FIXTURE,
    URL,
    changed,
    fake_fetch_days,
    fetcher,
    month_table,
    seed,
    served,
)

from tracker import clock
from tracker.errors import UserError
from tracker.pipeline import ingest
from tracker.records import lineage
from tracker.sources import SOURCES, stanford
from tracker.store import LocalBackend, Payload, Store


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    now = pd.Timestamp("2026-11-24 04:17:00", tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


@pytest.fixture
def local(tmp_path):
    return Store(LocalBackend(tmp_path))


def payload_from(body: bytes, encoding: str = "br"):
    return stanford.make_payload(DAY, URL, 200, body, encoding)


@pytest.mark.disable_socket
def test_the_store_keeps_the_day_in_brotli_and_the_decoded_file_is_the_fixture(
    local, tmp_path
):
    line = local.save(payload_from(brotli.compress(FIXTURE)))
    kept = (tmp_path / line["path"]).read_bytes()
    assert line["path"].endswith("heatmap-2026-11-22.json.br")
    assert len(kept) < len(FIXTURE)
    assert brotli.decompress(kept) == FIXTURE
    assert line["sha256"] == hashlib.sha256(FIXTURE).hexdigest()


@pytest.mark.disable_socket
def test_the_same_day_compressed_another_way_adds_no_payload(local):
    first = brotli.compress(FIXTURE, quality=11)
    other = brotli.compress(FIXTURE, quality=2)
    assert first != other
    stored = local.save(payload_from(first))
    again = local.save(payload_from(other))
    assert stored["stored"] and not again["stored"]
    assert again["path"] == stored["path"]
    assert len(local.payloads(stanford.SOURCE)) == 1


@pytest.mark.disable_socket
def test_a_file_sent_uncompressed_is_kept_in_brotli_with_the_same_decoded_file():
    payload = payload_from(FIXTURE, "")
    assert brotli.decompress(payload.content) == FIXTURE


@pytest.mark.disable_socket
def test_an_unknown_content_encoding_is_refused():
    with pytest.raises(OSError, match="gzip"):
        payload_from(b"x", "gzip")


@pytest.mark.enable_socket
def test_the_fetch_fails_against_a_server_whose_certificate_is_not_trusted(tls_server):
    port, *_ = tls_server
    with pytest.raises(OSError, match=f"{DAY}: ") as raised:
        stanford.fetch_days([DAY], None, "localhost", port)
    assert isinstance(raised.value.__cause__, ssl.SSLCertVerificationError)


@pytest.mark.enable_socket
def test_the_fetch_asks_for_brotli_and_returns_the_decoded_file_once_trusted(
    tls_server,
):
    port, cert, seen, *_ = tls_server
    context = ssl.create_default_context(cafile=cert)
    (payload,) = stanford.fetch_days([DAY], context, "localhost", port)
    assert seen == ["br"]
    assert payload.decoded == FIXTURE
    assert brotli.decompress(payload.content) == FIXTURE
    assert payload.name == "heatmap-2026-11-22.json.br"


@pytest.mark.enable_socket
def test_the_fetch_of_two_days_uses_one_connection(tls_server):
    port, cert, seen, connections, _ = tls_server
    days = [DAY, date(2026, 11, 23)]
    payloads = stanford.fetch_days(
        days, ssl.create_default_context(cafile=cert), "localhost", port
    )
    assert [p.name for p in payloads] == [
        "heatmap-2026-11-22.json.br",
        "heatmap-2026-11-23.json.br",
    ]
    assert len(seen) == 2
    assert len(connections) == 1


@pytest.mark.enable_socket
@pytest.mark.parametrize(
    ("status", "skip_missing"), [(404, False), (500, True)], ids=["404", "500"]
)
def test_the_fetch_raises_oserror_with_the_day_for_a_404_without_skip_missing_and_for_another_status(
    tls_server, status, skip_missing
):
    port, cert, _, _, answer = tls_server
    answer["status"] = status
    with pytest.raises(OSError, match=f"{DAY}: .*HTTP {status}"):
        stanford.fetch_days(
            [DAY],
            ssl.create_default_context(cafile=cert),
            "localhost",
            port,
            skip_missing=skip_missing,
        )


@pytest.mark.disable_socket
@pytest.mark.parametrize(
    ("fail", "text"),
    [
        ("timeout", "TimeoutError"),
        ("cut", "IncompleteRead"),
        ("body", "not valid brotli"),
    ],
)
def test_a_timeout_a_cut_answer_or_a_bad_body_raises_oserror_with_the_day(
    monkeypatch, fail, text
):
    connection_class = create_autospec(http.client.HTTPSConnection)
    connection = connection_class.return_value
    response = create_autospec(http.client.HTTPResponse, instance=True)
    response.status = 200
    response.getheader.return_value = "br"
    connection.getresponse.return_value = response
    if fail == "timeout":
        connection.request.side_effect = TimeoutError("timed out")
    elif fail == "cut":
        response.read.side_effect = http.client.IncompleteRead(b"abc", 10)
    else:
        response.read.return_value = b"not brotli"
    monkeypatch.setattr(stanford.http.client, "HTTPSConnection", connection_class)
    with pytest.raises(OSError, match=f"{DAY}: .*{text}"):
        stanford.fetch_days([DAY])
    connection.close.assert_called_once_with()


FIRST = date(2026, 11, 20)


def recording_fetcher(served_days: dict[date, bytes]):
    """A fetch function that serves `served_days` and records the days it is asked."""
    asked: list[date] = []
    serve = fetcher(served_days)

    def fetch(days):
        asked.extend(days)
        return serve(days)

    return fetch, asked


@pytest.mark.disable_socket
def test_the_catch_up_fetches_missing_days_and_the_stored_ones_again(local):
    days = [FIRST + timedelta(days=n) for n in range(5)]
    seed(local, {days[0]: FIXTURE, days[2]: FIXTURE})
    fetch, asked = recording_fetcher({day: FIXTURE for day in days[:4]})
    lines = stanford.catch_up(local, days[4], fetch)
    assert asked == days
    assert {line["name"]: line["stored"] for line in lines} == {
        "heatmap-2026-11-20.json.br": False,
        "heatmap-2026-11-21.json.br": True,
        "heatmap-2026-11-22.json.br": False,
        "heatmap-2026-11-23.json.br": True,
    }
    fetch, asked = recording_fetcher({day: FIXTURE for day in days})
    lines = stanford.catch_up(local, days[4], fetch)
    assert days[4] in asked
    assert [line["stored"] for line in lines] == [False] * 4 + [True]
    assert stanford.stored_days(local) == days


@pytest.mark.disable_socket
def test_the_first_run_stores_only_the_newest_day_and_the_table_starts_on_it(local):
    days = [FIRST + timedelta(days=n) for n in range(4)]
    fetch, asked = recording_fetcher({day: FIXTURE for day in days})
    stanford.catch_up(local, FIRST + timedelta(days=4), fetch)
    assert asked == [FIRST + timedelta(days=4), days[3]]
    assert stanford.stored_days(local) == [days[3]]
    table = stanford.context_table(stanford.decoded_files(local)).table
    assert set(table["day"]) == {days[3]}


@pytest.mark.disable_socket
def test_the_recheck_covers_the_last_seven_days_and_the_table_takes_the_new_file(
    local,
):
    days = [FIRST + timedelta(days=n) for n in range(8)]
    seed(local, {day: FIXTURE for day in days})
    fetch, asked = recording_fetcher(
        {day: FIXTURE for day in days} | {days[3]: changed(4)}
    )
    lines = stanford.catch_up(local, days[7] + timedelta(days=1), fetch)
    assert asked == [*days[1:], days[7] + timedelta(days=1)]
    assert [line["name"] for line in lines if line["stored"]] == [
        "heatmap-2026-11-23.json.br"
    ]
    table = stanford.context_table(stanford.decoded_files(local)).table
    on_day = table[(table["day"] == days[3]) & (table["h3_index"] == "842da2dffffffff")]
    assert on_day["low_quality_count"].tolist() == [4]


def day_payloads(count: int):
    return [
        stanford.make_payload(
            FIRST + timedelta(days=n),
            URL,
            200,
            brotli.compress(changed(n + 1)),
            "br",
        )
        for n in range(count)
    ]


@pytest.mark.disable_socket
def test_the_first_run_probes_at_most_fourteen_days_then_raises_oserror(local):
    asked = []

    def nothing_published(days):
        asked.append(list(days))
        return []

    today = date(2026, 11, 24)
    with pytest.raises(OSError, match="last 14 days"):
        stanford.catch_up(local, today, nothing_published)
    assert asked == [[today - timedelta(days=back)] for back in range(14)]
    assert local.payloads(stanford.SOURCE) == []


@pytest.mark.disable_socket
def test_the_catch_up_saves_in_groups_of_fifty_payloads(tmp_path):
    commits = []

    class CountingBackend(LocalBackend):
        def commit(self, files, message):
            commits.append(len(day_files(files)))
            super().commit(files, message)

    def day_files(files):
        return [path for path in files if path.endswith(".json.br")]

    counting = Store(CountingBackend(tmp_path))
    lines = stanford.catch_up(
        counting, date(2026, 11, 24), lambda days: day_payloads(101)
    )
    assert len(lines) == 101
    assert commits == [50, 50, 1]


@pytest.mark.enable_socket
def test_the_default_fetcher_of_the_catch_up_skips_a_day_that_is_not_published(
    tls_server, local, monkeypatch
):
    port, cert, _, _, answer = tls_server
    monkeypatch.setattr(
        stanford,
        "fetch_days",
        functools.partial(
            stanford.fetch_days,
            context=ssl.create_default_context(cafile=cert),
            host="localhost",
            port=port,
        ),
    )
    seed(local, {FIRST: FIXTURE})
    today = FIRST + timedelta(days=1)
    answer["files"] = served({FIRST: FIXTURE})
    lines = stanford.catch_up(local, today)
    assert answer["paths"] == [
        "/data/jamming/2026/11/20/heatmap.json",
        "/data/jamming/2026/11/21/heatmap.json",
    ]
    assert [line["name"] for line in lines] == ["heatmap-2026-11-20.json.br"]
    assert stanford.stored_days(local) == [FIRST]


@pytest.mark.disable_socket
@pytest.mark.parametrize(
    "bare",
    [b"[]", b'{"license":"x"}', b'{"data":{"h3Index":"a"}}'],
    ids=["not-an-object", "no-data", "data-not-a-list"],
)
def test_a_file_that_is_not_an_object_with_a_data_list_stops_the_table(bare):
    with pytest.raises(UserError, match="2026-11-22 file is not an object"):
        stanford.context_table({"heatmap-2026-11-22.json.br": bare})


@pytest.mark.disable_socket
def test_the_table_reads_the_fixture_with_no_network():
    table = stanford.context_table({"heatmap-2026-11-22.json.br": FIXTURE}).table
    assert list(table.columns) == stanford.COLUMNS
    assert len(table) == 4
    assert table["day"].tolist() == [DAY] * 4


@pytest.mark.disable_socket
def test_the_table_keeps_the_cells_whose_centre_is_in_the_area_only():
    table = stanford.context_table({"heatmap-2026-11-22.json.br": FIXTURE}).table
    assert "84daaa5ffffffff" not in set(table["h3_index"])
    assert "842da2dffffffff" in set(table["h3_index"])


@pytest.mark.disable_socket
def test_the_table_has_the_counts_and_the_percentage_and_keeps_a_one_aircraft_cell():
    table = stanford.context_table({"heatmap-2026-11-22.json.br": FIXTURE}).table
    cell = table[table["h3_index"] == "842da2dffffffff"].iloc[0]
    assert (cell["low_quality_count"], cell["total_aircraft_count"]) == (5, 27)
    assert cell["low_quality_percent"] == pytest.approx(5 / 27 * 100)
    one = table[table["total_aircraft_count"] == 1]
    assert one["h3_index"].tolist() == ["843860bffffffff"]


@pytest.mark.disable_socket
@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'"lowQualityCount":8', b'"lowQualityCount":93'),
        (
            b'"lowQualityCount":0,"totalAircraftCount":35',
            b'"lowQualityCount":3,"totalAircraftCount":0',
        ),
    ],
)
def test_a_row_with_more_low_quality_aircraft_than_aircraft_stops_the_table(old, new):
    with pytest.raises(
        UserError,
        match="2026-11-22 cell 84.*lowQualityCount is above totalAircraftCount",
    ):
        stanford.context_table(
            {"heatmap-2026-11-22.json.br": FIXTURE.replace(old, new)}
        )


@pytest.mark.disable_socket
def test_the_lineage_takes_the_decoded_files_and_refuses_the_stored_bytes(
    local, monkeypatch, tmp_path
):
    seed(local, {DAY: FIXTURE})
    seed(local, {DAY: changed(4)})
    files = stanford.decoded_files(local)
    record = lineage(stanford.SOURCE, files, local, rows=4, updated_by_source=None)
    (entry,) = record["payloads"]
    assert entry["sha256"] == hashlib.sha256(changed(4)).hexdigest()
    assert entry["path"] == local.payloads(stanford.SOURCE)[-1]["path"]
    stored = (tmp_path / entry["path"]).read_bytes()
    with pytest.raises(UserError, match="not in the manifest"):
        lineage(
            stanford.SOURCE,
            {"heatmap-2026-11-22.json.br": stored},
            local,
            rows=4,
            updated_by_source=None,
        )


@pytest.mark.disable_socket
def test_the_clean_store_holds_one_file_per_month_and_a_run_rewrites_only_its_months(
    local,
):
    days = [date(2026, 10, 30) + timedelta(days=n) for n in range(3)]
    seed(local, {day: FIXTURE for day in days})
    assert stanford.write_months(local, ["2026-10", "2026-11"]) == [
        "clean/stanford/2026-10.parquet",
        "clean/stanford/2026-11.parquet",
    ]
    assert set(month_table(local, "2026-10")["day"]) == set(days[:2])
    assert set(month_table(local, "2026-11")["day"]) == {days[2]}
    october = (local.backend.root / "clean/stanford/2026-10.parquet").read_bytes()

    served_days = {days[0]: FIXTURE, days[1]: FIXTURE, days[2]: changed(4)}
    lines = stanford.catch_up(local, date(2026, 11, 2), fetcher(served_days))
    assert stanford.fetched_months(lines) == ["2026-10", "2026-11"]
    assert stanford.write_months(local, stanford.fetched_months(lines)) == [
        "clean/stanford/2026-11.parquet"
    ]
    october_path = local.backend.root / "clean/stanford/2026-10.parquet"
    assert october_path.read_bytes() == october
    november = month_table(local, "2026-11")
    cell = november[november["h3_index"] == "842da2dffffffff"]
    assert cell["low_quality_count"].tolist() == [4]


@pytest.mark.disable_socket
def test_a_recheck_with_no_change_and_a_month_with_the_same_bytes_rewrite_no_month(
    local,
):
    days = {DAY: FIXTURE}
    stanford.catch_up(local, DAY, fetcher(days))
    stanford.write_months(local, ["2026-11"])
    commits = []
    commit = local.backend.commit
    local.backend.commit = lambda files, message: (
        commits.append(sorted(files)),
        commit(files, message),
    )
    lines = stanford.catch_up(local, DAY, fetcher(days))
    assert stanford.fetched_months(lines) == ["2026-11"]
    assert stanford.write_months(local, stanford.fetched_months(lines)) == []
    assert not [
        path for files in commits for path in files if path.endswith(".parquet")
    ]


@pytest.mark.disable_socket
def test_a_month_whose_write_failed_is_rebuilt_by_a_run_that_finds_no_change(local):
    days = {DAY: FIXTURE}
    stanford.catch_up(local, DAY, fetcher(days))
    assert not (local.backend.root / "clean/stanford/2026-11.parquet").exists()

    lines = stanford.catch_up(local, DAY, fetcher(days))
    assert not any(line["stored"] for line in lines)
    assert stanford.write_months(local, stanford.fetched_months(lines)) == [
        "clean/stanford/2026-11.parquet"
    ]
    assert set(month_table(local, "2026-11")["day"]) == {DAY}


@pytest.mark.disable_socket
def test_the_month_build_reads_the_stored_days_of_its_months_only(local):
    days = [date(2026, 10, 31) + timedelta(days=n) for n in range(3)]
    seed(local, {day: FIXTURE for day in days})
    reads = []
    latest = local.latest
    local.latest = lambda source, name: (reads.append(name), latest(source, name))[1]
    files = stanford.decoded_files(local, {"2026-11"})
    assert sorted(files) == [
        "heatmap-2026-11-01.json.br",
        "heatmap-2026-11-02.json.br",
    ]
    assert sorted(reads) == sorted(files)


@pytest.mark.disable_socket
def test_a_server_error_fails_this_source_only_and_leaves_the_table_as_it_was(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(tmp_path / "store"))
    local = Store(LocalBackend(tmp_path / "store"))
    seed(local, {DAY: FIXTURE})
    stanford.write_months(local, {"2026-11"})
    before = {
        path: local.backend.read(path)
        for path in ("clean/stanford/2026-11.parquet", "clean/stanford.json")
    }
    fake_fetch_days(monkeypatch, OSError(f"{DAY}: {URL}: HTTP 500"))
    monkeypatch.setattr(
        SOURCES["eodi"].adapter,
        "extract",
        lambda: [
            Payload("eodi", name, content, f"https://e/{name}", 200)
            for name, content in recorded_payloads("eodi").items()
        ],
    )
    registry = {key: SOURCES[key] for key in (stanford.SOURCE, "eodi")}
    monkeypatch.setattr(ingest, "SOURCES", registry)

    failures = ingest.run("live")

    assert list(failures) == [stanford.SOURCE]
    assert "HTTP 500" in failures[stanford.SOURCE]
    assert {path: local.backend.read(path) for path in before} == before
    assert local.backend.read("clean/eodi.parquet") is not None
