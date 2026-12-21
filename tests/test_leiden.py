"""The Leiden adapter on a hand-written sample of the EventData sheet."""

import json

import pandas as pd
import pytest
from conftest import FIXTURES, LEIDEN_LINK, workbook_bytes

from tracker.errors import UserError
from tracker.schema import validate
from tracker.sources import leiden

SAMPLE = FIXTURES / "leiden_eventdata.csv"
LINK = LEIDEN_LINK


def event_data(
    tmp_path, raw: pd.DataFrame, links: dict[int, str] | None = None
) -> pd.DataFrame:
    """Write `raw` as an xlsx file with hyperlinks, and read it as `normalize` does.

    Cells that look like a date become real dates, as in the download. `links`
    maps a row position to the hyperlink target of its "What" cell.
    """
    path = tmp_path / "RussianOps.xlsx"
    path.write_bytes(workbook_bytes(raw, links))
    return leiden.read_workbook(str(path))


@pytest.fixture
def events(tmp_path) -> pd.DataFrame:
    return leiden.map_frame(event_data(tmp_path, pd.read_csv(SAMPLE), {1: LINK}))


def test_normalize_follows_schema(events):
    validate(events)
    # The three note rows below the events are dropped.
    assert len(events) == 7
    unknown_month = events["event_id"] == "leiden:ed264516da77"
    assert (events.loc[unknown_month, "date_precision"] == "year").all()
    assert (events.loc[~unknown_month, "date_precision"] == "month").all()
    assert (events["event_status"] == "confirmed").all()
    assert events["drone_presence"].isna().all()
    assert (events["actors"] == "RU").all()
    assert (events["attribution"] == "assessed").all()
    assert (events["attributed_by"] == "Leiden University dataset (B. Schuurman)").all()
    assert events[["lat", "lon"]].isna().all().all()


@pytest.mark.parametrize(
    ("event_id", "expected"),
    [
        (
            "leiden:a6a0e7c45896",
            {
                "date": "2022-01-01",
                "end_date": "2022-12-31",
                "countries": "",
                "geo_precision": "sea",
                "domain": "espionage",
                "category": "reconnaissance",
                "url": leiden.DATASET_URL,
            },
        ),
        (
            "leiden:1dd47a0d91c9",
            {
                "date": "2022-03-01",
                "end_date": "2022-08-30",
                "countries": "AT;DE",
                "place": "Austria; Germany",
                "geo_precision": "country",
                "domain": "information",
                "category": "influence_operation",
                "subcategory": "Influence operation",
                "url": LINK,
            },
        ),
        (
            "leiden:3b7aef22c6d4",
            {
                "end_date": "",
                "countries": "EE",
                "domain": "information",
                "category": "symbolic_vandalism",
            },
        ),
        (
            "leiden:ed264516da77",
            {
                "date": "2023-01-01",
                "date_precision": "year",
                "countries": "NL",
                "domain": "sabotage",
                "category": "sabotage",
            },
        ),
        (
            "leiden:9758c68a3b4d",
            {
                "title": "Arson at a warehouse in Berlin (fictitious sample)",
                "countries": "DE",
                "domain": "sabotage",
                "category": "arson",
            },
        ),
        (
            "leiden:7b41580d6722",
            {
                "countries": "CZ;GB;DE",
                "domain": "other",
                "category": "instrumentalised_migration",
            },
        ),
        (
            "leiden:c8c12cff9e70",
            {
                "date": "2025-12-01",
                "end_date": "2025-12-20",
                "countries": "PL;DE",
                "geo_precision": "country",
                "domain": "sabotage",
                "category": "sabotage",
                "subcategory": "Sabotage (preparation)",
            },
        ),
    ],
)
def test_normalize_maps_values(events, event_id, expected):
    row = events.set_index("event_id").loc[event_id]
    assert row[list(expected)].fillna("").to_dict() == expected


def test_every_label_maps_to_a_valid_pair(tmp_path):
    row = pd.read_csv(SAMPLE).iloc[[2]]
    raw = pd.concat(
        [
            row.assign(EventCategory=label, What=f"Event {position}")
            for position, label in enumerate(leiden.CATEGORY)
        ],
        ignore_index=True,
    )
    events = leiden.map_frame(event_data(tmp_path, raw))
    validate(events)
    assert events["subcategory"].tolist() == list(leiden.CATEGORY)


def test_an_empty_end_cell_gives_an_empty_end_date(tmp_path):
    raw = pd.read_csv(SAMPLE)
    raw.loc[0, "IncidentDateEnd"] = None
    events = leiden.map_frame(event_data(tmp_path, raw))
    assert events["end_date"].iloc[0] == ""


def test_unknown_end_text_stops_the_ingestion(tmp_path):
    raw = pd.read_csv(SAMPLE)
    raw.loc[0, "IncidentDateEnd"] = "Ongoing"
    with pytest.raises(ValueError, match="IncidentDateEnd"):
        leiden.map_frame(event_data(tmp_path, raw))


def test_unknown_country_stops_the_ingestion(tmp_path):
    raw = pd.read_csv(SAMPLE)
    raw.loc[2, "Where"] = "AU"
    with pytest.raises(UserError, match="AU"):
        leiden.map_frame(event_data(tmp_path, raw))


def test_unknown_category_fails_validation(tmp_path):
    raw = pd.read_csv(SAMPLE)
    raw.loc[2, "EventCategory"] = "Cyber attack"
    with pytest.raises(ValueError, match="without domain"):
        validate(leiden.map_frame(event_data(tmp_path, raw)))


def test_event_ids_are_hashes(tmp_path):
    ids = leiden.event_ids(
        event_data(tmp_path, pd.read_csv(SAMPLE)).dropna(subset=["IncidentYear"])
    )
    assert len(ids) == 7
    assert ids.str.fullmatch(r"leiden:[0-9a-f]{12}").all()
    assert ids.is_unique


def test_event_ids_survive_shuffle_and_renumbering(tmp_path):
    raw = event_data(tmp_path, pd.read_csv(SAMPLE)).dropna(subset=["IncidentYear"])
    shuffled = raw.sample(frac=1, random_state=1).reset_index(drop=True)
    assert set(leiden.event_ids(shuffled)) == set(leiden.event_ids(raw))


def test_event_ids_survive_a_dropped_row(tmp_path):
    raw = event_data(tmp_path, pd.read_csv(SAMPLE)).dropna(subset=["IncidentYear"])
    kept = raw.drop(raw.index[0]).reset_index(drop=True)
    assert set(leiden.event_ids(kept)) == set(leiden.event_ids(raw)) - {
        leiden.event_ids(raw).iloc[0]
    }


def test_missing_what_gives_the_same_id_as_an_empty_what(tmp_path):
    raw = event_data(tmp_path, pd.read_csv(SAMPLE)).dropna(subset=["IncidentYear"])
    missing = raw.assign(What=None)
    empty = raw.assign(What="")
    assert (leiden.event_ids(missing) == leiden.event_ids(empty)).all()


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_other_licence_stops_the_run():
    answer = load("leiden_dataverse_version.json")
    answer["data"]["license"]["name"] = "CC BY-NC-SA 4.0"
    with pytest.raises(ValueError, match="CC BY-NC-SA 4.0"):
        leiden.check_version(answer)


def test_new_version_stops_the_run_and_names_it():
    answer = load("leiden_dataverse_version.json")
    answer["data"]["versionNumber"] = 5
    with pytest.raises(ValueError, match="Version 5.0"):
        leiden.check_version(answer)


def test_spreadsheet_id_is_read_from_the_file_list():
    assert leiden.spreadsheet_id(load("leiden_dataverse_files.json")) == 13350817


def test_file_list_without_one_spreadsheet_stops_the_run():
    answer = load("leiden_dataverse_files.json")
    answer["data"][0]["dataFile"]["filename"] = "notes.pdf"
    with pytest.raises(ValueError, match="one .xlsx"):
        leiden.spreadsheet_id(answer)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://a.org/p?utm_source=x.com", "https://a.org/p"),
        ("https://a.org/p?id=3&utm_medium=m&utm_source=x.com", "https://a.org/p?id=3"),
        (" https://a.org/p?id=3 ", "https://a.org/p?id=3"),
        ("https://a.org/p?q=a%20b+c&z=1&a=2", "https://a.org/p?q=a%20b+c&z=1&a=2"),
        ("https://a.org/p?", "https://a.org/p?"),
    ],
)
def test_tracking_parameters_are_removed_from_links(url, expected):
    assert leiden.strip_tracking(url) == expected


def test_extract_checks_the_version_then_keeps_the_downloads_as_served(serve_http):
    version = (FIXTURES / "leiden_dataverse_version.json").read_bytes()
    files = (FIXTURES / "leiden_dataverse_files.json").read_bytes()
    file_url = "https://dataverse.harvard.edu/api/access/datafile/13350817"
    serve_http(
        {
            leiden.VERSION_URL: (version, 203),
            leiden.FILES_URL: files,
            file_url: (b"xlsx bytes", 202),
        }
    )
    workbook, answer = leiden.ADAPTER.extract()
    assert (workbook.name, workbook.url, workbook.status) == (
        leiden.WORKBOOK_NAME,
        file_url,
        202,
    )
    assert workbook.content == b"xlsx bytes"
    assert (answer.name, answer.url, answer.content, answer.status) == (
        leiden.VERSION_NAME,
        leiden.VERSION_URL,
        version,
        203,
    )


def test_the_date_of_the_last_change_is_the_release_time_of_the_stored_answer():
    version = (FIXTURES / "leiden_dataverse_version.json").read_bytes()
    files = {leiden.WORKBOOK_NAME: b"x", leiden.VERSION_NAME: version}
    assert leiden.ADAPTER.updated_by_source(files) == "2026-01-13T14:22:43Z"


@pytest.mark.parametrize(
    ("release", "expected"),
    [("", None), ("2026-01-13T15:22:43+01:00", "2026-01-13T14:22:43Z")],
    ids=["empty-gives-none", "offset-is-converted"],
)
def test_the_release_time_is_empty_or_converted_to_utc(release, expected):
    version = json.dumps({"data": {"releaseTime": release}}).encode()
    files = {leiden.VERSION_NAME: version}
    assert leiden.ADAPTER.updated_by_source(files) == expected


def test_a_release_time_that_is_not_iso_8601_stops_the_refresh():
    version = json.dumps({"data": {"releaseTime": "13 January 2026"}}).encode()
    with pytest.raises(ValueError):
        leiden.ADAPTER.updated_by_source({leiden.VERSION_NAME: version})


def test_a_store_without_the_version_answer_gives_no_date():
    assert leiden.ADAPTER.updated_by_source({leiden.WORKBOOK_NAME: b"x"}) is None
