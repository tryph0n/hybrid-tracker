"""The EODI adapter on recorded samples of the two upstream files."""

import json

import pandas as pd
import pytest
from conftest import FIXTURES

from tracker.schema import validate
from tracker.sources import eodi

LOCATED = FIXTURES / "eodi_incidentes.csv"
UNLOCATED = FIXTURES / "eodi_sin_ubicacion.json"


@pytest.fixture
def events() -> pd.DataFrame:
    return eodi.ADAPTER.normalize(
        {
            eodi.LOCATED_NAME: LOCATED.read_bytes(),
            eodi.UNLOCATED_NAME: UNLOCATED.read_bytes(),
        }
    )


def test_normalize_follows_schema(events):
    validate(events)
    assert len(events) == 9 + 4


@pytest.mark.parametrize(
    ("native_id", "expected"),
    [
        (
            "EODI-2024-00003",
            {
                "date": "2024-12-23",
                "countries": "NL",
                "place": "Vught, Netherlands",
                "lat": 51.65333,
                "lon": 5.2875,
                "category": "drone_overflight",
                "subcategory": "sobrevuelo",
                "event_status": "confirmed",
                "domain": "air",
                "end_date": "",
                "geo_precision": "exact",
                "actors": "",
                "actor_name": "",
                "attribution": "none",
                "attributed_by": "",
            },
        ),
        (
            "EODI-2025-00233",
            {
                "actors": "RU",
                "attribution": "official",
                "attributed_by": "Kancelaria Prezesa Rady Ministrów",
                "countries": "PL",
            },
        ),
        (
            "EODI-2026-00140",
            {
                "actors": "UA",
                "attribution": "official",
                "attributed_by": "Nacionālie bruņotie spēki",
                "category": "airspace_incursion",
            },
        ),
        (
            "EODI-2025-00212",
            {
                "actors": "RU",
                "attribution": "official",
                "attributed_by": "Președintele Republicii Moldova",
                "event_status": "confirmed",
                "geo_precision": "place",
            },
        ),
        ("EODI-2026-00148", {"date": "2026-09-26"}),
        ("EODI-2025-00042", {"date": "2025-09-22", "date_precision": "day"}),
        ("EODI-2025-00112", {"date": "2025-10-04", "end_date": "2025-10-05"}),
        (
            "EODI-2025-00140",
            {
                "countries": "NO",
                "place": "Arna, Norway",
                "title": (
                    "Residents report several possible drone sightings "
                    "over Arna, Norway, to police"
                ),
                "category": "drone_overflight",
                "event_status": "unconfirmed",
                "attribution": "none",
                "geo_precision": "place",
                "end_date": "",
                "url": "https://droneobservatory.eu/EODI-2025-00140",
            },
        ),
        (
            "EODI-2025-00222",
            {
                "date": "2025-02-02",
                "end_date": "2025-02-02",
                "countries": "MD",
                "geo_precision": "country",
            },
        ),
        (
            "EODI-2026-00084",
            {
                "countries": "RO",
                "place": "Tulcea, Romania",
                "geo_precision": "region",
            },
        ),
        (
            "EODI-2025-00010",
            {"date_precision": "approximate", "date": "2025-09-13", "countries": "PL"},
        ),
    ],
)
def test_normalize_maps_values(events, native_id, expected):
    row = events.set_index("event_id").loc[f"eodi:{native_id}"]
    assert row[list(expected)].fillna("").to_dict() == expected


def test_located_and_unlocated_coordinates(events):
    unlocated_ids = {
        "eodi:EODI-2025-00140",
        "eodi:EODI-2025-00212",
        "eodi:EODI-2025-00222",
        "eodi:EODI-2026-00084",
    }
    unlocated = events["event_id"].isin(unlocated_ids)
    assert unlocated.sum() == 4
    assert events.loc[unlocated, ["lat", "lon"]].isna().all().all()
    assert events.loc[~unlocated, ["lat", "lon"]].notna().all().all()


def unknown_actor(located):
    located.loc[0, "atribucion_actor"] = "Narnia"


def authority_without_actor(located):
    located.loc[0, "estado"] = "confirmado"
    located.loc[0, "atribucion_actor"] = pd.NA
    located.loc[0, "atribucion_autoridad"] = "Some authority"


def unknown_nivel(located):
    located.loc[0, ["latitud", "longitud"]] = pd.NA
    located["nivel"] = "barrio"


def unknown_date_precision(located):
    located.loc[0, "inicio_precision"] = "semana"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (unknown_actor, "ACTOR_CODES"),
        (authority_without_actor, "Attribution without an actor: EODI-"),
        (unknown_nivel, "GEO_PRECISION"),
        (unknown_date_precision, "DATE_PRECISION"),
    ],
)
def test_an_unknown_upstream_value_stops_the_ingestion(change, message):
    located = pd.read_csv(LOCATED)
    change(located)
    with pytest.raises(ValueError, match=message):
        eodi.map_frame(located)


def unlocated_with(change) -> bytes:
    payload = json.loads(UNLOCATED.read_text(encoding="utf-8"))
    change(payload["incidentes"][1])
    return json.dumps(payload).encode()


def attribution_missing(incident):
    incident["atribucion"] = None


def actor_that_is_not_a_state(incident):
    incident["atribucion"]["tipo"] = "organizacion"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (attribution_missing, "Attribution without an actor: EODI-2025-00212"),
        (actor_that_is_not_a_state, "is not a state"),
    ],
)
def test_an_attribution_that_the_adapter_does_not_know_stops_the_ingestion(
    change, message
):
    files = {
        eodi.LOCATED_NAME: LOCATED.read_bytes(),
        eodi.UNLOCATED_NAME: unlocated_with(change),
    }
    with pytest.raises(ValueError, match=message):
        eodi.ADAPTER.normalize(files)


@pytest.mark.parametrize(
    ("native_id", "status", "presence"),
    [
        ("EODI-2024-00003", "confirmed", "confirmed"),
        ("EODI-2025-00010", "confirmed", "not_confirmed"),
        ("EODI-2025-00042", "confirmed", "not_substantiated"),
        ("EODI-2025-00112", "confirmed", "ruled_out"),
        ("EODI-2025-00233", "confirmed", "confirmed"),
        ("EODI-2025-00140", "unconfirmed", "not_confirmed"),
    ],
)
def test_the_status_comes_from_estado_and_the_drone_presence_from_presencia_dron(
    events, native_id, status, presence
):
    row = events.set_index("event_id").loc[f"eodi:{native_id}"]
    assert (row["event_status"], row["drone_presence"]) == (status, presence)


def test_a_denied_incident_gets_the_status_dismissed_in_both_files():
    located = LOCATED.read_text(encoding="utf-8").replace(
        ",confirmado,", ",desmentido,", 1
    )
    unlocated = json.loads(UNLOCATED.read_text(encoding="utf-8"))
    for incident in unlocated["incidentes"]:
        if incident["id"] == "EODI-2025-00140":
            incident["estado"]["actual"] = "desmentido"
    frame = eodi.ADAPTER.normalize(
        {
            eodi.LOCATED_NAME: located.encode(),
            eodi.UNLOCATED_NAME: json.dumps(unlocated).encode(),
        }
    )
    validate(frame)
    status = frame.set_index("event_id")["event_status"]
    assert status["eodi:EODI-2024-00003"] == "dismissed"
    assert status["eodi:EODI-2025-00140"] == "dismissed"


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("tipo", "globo", "without category"),
        ("presencia_dron", "probable", "Unknown drone_presence values"),
        ("estado", "negado", "without event_status"),
    ],
)
def test_unknown_upstream_label_fails_validation(column, value, message):
    located = pd.read_csv(LOCATED)
    located.loc[0, column] = value
    with pytest.raises(ValueError, match=message):
        validate(eodi.map_frame(located))


def edited_payloads(edit) -> dict[str, bytes]:
    """The two fixture files, with the located CSV lines changed by `edit`."""
    lines = LOCATED.read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    return {
        eodi.LOCATED_NAME: ("\n".join(edit(header, lines)) + "\n").encode(),
        eodi.UNLOCATED_NAME: UNLOCATED.read_bytes(),
    }


@pytest.mark.parametrize("cell", ["NA", ""])
def test_payloads_read_the_country_cell_as_written(cell):
    def edit(header, lines):
        row = lines[1].split(",")
        row[header.index("pais")] = cell
        return [lines[0], ",".join(row), *lines[2:]]

    events = eodi.ADAPTER.normalize(edited_payloads(edit))
    countries = events.loc[events["event_id"] == "eodi:EODI-2024-00003", "countries"]
    if cell:
        assert countries.item() == cell
    else:
        assert pd.isna(countries.item())


def test_extract_keeps_both_downloads_as_served(serve_http):
    served = {
        eodi.LOCATED_URL: LOCATED.read_bytes(),
        eodi.UNLOCATED_URL: UNLOCATED.read_bytes(),
    }
    serve_http(served)
    payloads = eodi.ADAPTER.extract()
    assert [(p.name, p.url, p.status) for p in payloads] == [
        (eodi.LOCATED_NAME, eodi.LOCATED_URL, 200),
        (eodi.UNLOCATED_NAME, eodi.UNLOCATED_URL, 200),
    ]
    assert [p.content for p in payloads] == list(served.values())


def unlocated_with_dates(*dates: str | None) -> bytes:
    document = json.loads(UNLOCATED.read_bytes())
    for incident, date in zip(document["incidentes"], dates, strict=False):
        if date:
            incident["control"] = {
                "ultima_actualizacion": {"valor": date, "precision": "minuto"}
            }
    return json.dumps(document).encode()


def test_the_date_of_the_last_change_is_the_newest_row_date_of_the_download(
    serve_http,
):
    serve_http(
        {
            eodi.LOCATED_URL: LOCATED.read_bytes(),
            eodi.UNLOCATED_URL: unlocated_with_dates(
                "2026-11-12T14:00Z", "2026-11-14T09:05Z"
            ),
        }
    )
    files = {p.name: p.content for p in eodi.ADAPTER.extract()}
    assert eodi.ADAPTER.updated_by_source(files) == "2026-11-14T09:05:00Z"


def test_the_newest_date_can_come_from_the_csv_file():
    files = {
        eodi.LOCATED_NAME: LOCATED.read_bytes(),
        eodi.UNLOCATED_NAME: unlocated_with_dates("2026-11-01T00:00Z"),
    }
    assert eodi.ADAPTER.updated_by_source(files) == "2026-11-12T14:17:00Z"


def test_a_file_set_without_a_row_date_gives_no_date():
    header_only = LOCATED.read_bytes().split(b"\n")[0] + b"\n"
    files = {
        eodi.LOCATED_NAME: header_only,
        eodi.UNLOCATED_NAME: UNLOCATED.read_bytes(),
    }
    assert eodi.ADAPTER.updated_by_source(files) is None
