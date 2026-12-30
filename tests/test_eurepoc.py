"""The EuRepoC adapter on recorded record answers and hand-written rows."""

import hashlib
import io
import json
from copy import deepcopy
from datetime import date

import pandas as pd
import pytest
from conftest import FIXTURES

from tracker import curation
from tracker.errors import UserError
from tracker.reference import actors
from tracker.sources import eurepoc

NEWER = 23000000
CONTENT = {
    "eurepoc_global_dataset_1_3.csv": b"global rows",
    "eurepoc_attribution_dataset_1.3.csv": b"attribution rows",
}


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def record() -> dict:
    """The recorded 1.3.2 answer, with the md5 of the fake file contents."""
    answer = load("eurepoc_record.json")
    for entry in answer["files"]:
        if entry["key"] in CONTENT:
            entry["checksum"] = "md5:" + hashlib.md5(CONTENT[entry["key"]]).hexdigest()
    return answer


def serve(
    serve_http, answer: dict, latest: int, search: dict, status: int = 200
) -> None:
    served = {
        eurepoc.RECORD_URL: (json.dumps(answer).encode(), status),
        answer["links"]["latest"]: json.dumps({"id": latest}).encode(),
        eurepoc.SEARCH_URL: json.dumps(search).encode(),
    }
    for name, content in CONTENT.items():
        url = eurepoc.FILE_URL.format(record=eurepoc.RECORD_ID, name=name)
        served[url] = (content, status)
    serve_http(served)


def tampered(**changes):
    answer = record()
    metadata = answer["metadata"]
    if "licence" in changes:
        metadata["license"]["id"] = changes["licence"]
    if "version" in changes:
        metadata["version"] = changes["version"]
    if "md5" in changes:
        for entry in answer["files"]:
            if entry["key"] == "eurepoc_global_dataset_1_3.csv":
                entry["checksum"] = "md5:" + "0" * 32
    return answer


def newer_search() -> dict:
    search = deepcopy(load("eurepoc_search.json"))
    search["hits"]["hits"].append(
        {
            "id": NEWER,
            "created": "2026-01-01T00:00:00+00:00",
            "metadata": {"title": eurepoc.TITLE},
        }
    )
    return search


@pytest.mark.parametrize(
    ("answer", "latest", "search", "record_id"),
    [
        (tampered(licence="cc-by-4.0"), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
        (tampered(version="1.4.0"), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
        (tampered(), NEWER, None, NEWER),
        (tampered(), eurepoc.RECORD_ID, newer_search(), NEWER),
        (tampered(md5=True), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
    ],
    ids=["licence", "version", "latest", "title-search", "md5"],
)
def test_extract_stops_and_names_the_record(
    serve_http, answer, latest, search, record_id
):
    serve(serve_http, answer, latest, search or load("eurepoc_search.json"))
    with pytest.raises(UserError, match=str(record_id)):
        eurepoc.ADAPTER.extract()


@pytest.mark.parametrize(
    ("answer", "latest", "search", "record_id"),
    [
        (tampered(licence="cc-by-4.0"), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
        (tampered(version="1.4.0"), eurepoc.RECORD_ID, None, eurepoc.RECORD_ID),
        (tampered(), NEWER, None, NEWER),
        (tampered(), eurepoc.RECORD_ID, newer_search(), NEWER),
    ],
    ids=["licence", "version", "latest", "title-search"],
)
def test_extract_checks_the_record_before_it_downloads_a_file(
    serve_http, answer, latest, search, record_id
):
    serve_http(
        {
            eurepoc.RECORD_URL: json.dumps(answer).encode(),
            answer["links"]["latest"]: json.dumps({"id": latest}).encode(),
            eurepoc.SEARCH_URL: json.dumps(
                search or load("eurepoc_search.json")
            ).encode(),
        }
    )
    with pytest.raises(UserError, match=str(record_id)):
        eurepoc.ADAPTER.extract()


def test_extract_returns_the_two_csv_files_and_the_record_answer(serve_http):
    serve(serve_http, record(), eurepoc.RECORD_ID, load("eurepoc_search.json"), 203)
    payloads = eurepoc.ADAPTER.extract()
    assert {payload.status for payload in payloads} == {203}
    assert {payload.name: payload.content for payload in payloads} == {
        eurepoc.GLOBAL_NAME: CONTENT["eurepoc_global_dataset_1_3.csv"],
        eurepoc.ATTRIBUTION_NAME: CONTENT["eurepoc_attribution_dataset_1.3.csv"],
        eurepoc.RECORD_NAME: json.dumps(record()).encode(),
    }
    urls = {payload.name: payload.url for payload in payloads}
    assert urls[eurepoc.GLOBAL_NAME] == (
        "https://zenodo.org/api/records/14965395/files/"
        "eurepoc_global_dataset_1_3.csv/content"
    )
    assert urls[eurepoc.ATTRIBUTION_NAME] == (
        "https://zenodo.org/api/records/14965395/files/"
        "eurepoc_attribution_dataset_1.3.csv/content"
    )


@pytest.mark.parametrize(
    ("keys", "message"),
    [
        (
            ["eurepoc_global_dataset_1_3.csv", "eurepoc_global_dataset_1_2.csv"],
            "two files match",
        ),
        (["eurepoc_global_dataset_1_3.csv", "readme.txt"], "no file for"),
    ],
    ids=["two-files-of-one-prefix", "no-file-of-one-prefix"],
)
def test_select_files_stops_on_a_wrong_file_list(keys, message):
    record = {"id": 1, "files": [{"key": key} for key in keys]}
    with pytest.raises(UserError, match=message):
        eurepoc.select_files(record)


GLOBAL_COLUMNS = [
    "incident_id",
    "start_date",
    "receiver_country_alpha_2_code",
    "receiver_country",
    "end_date",
]
ATTRIBUTION_COLUMNS = [
    "incident_id",
    "initiator_alpha_2",
    "initiator_category",
    "initiator_subcategory",
]
STATE = ("RU", "State", "Not available")
CRIMINAL = ("RU", "Non-state-group", "Criminal(s)")
HIRE = ("RU", "Non-state-group", eurepoc.FOR_HIRE)


def files(incidents: list[tuple], attributions: list[tuple]) -> dict[str, bytes]:
    """Write rows as the two CSV files: incident `i` is the row `i` of `incidents`."""
    padding = ["Not available"] * (len(GLOBAL_COLUMNS) - 1)
    rows = pd.DataFrame(
        [(str(i), *(*row, *padding[len(row) :])) for i, row in enumerate(incidents)],
        columns=GLOBAL_COLUMNS,
    )
    attributed = pd.DataFrame(
        [(str(i), *row) for i, group in attributions for row in group],
        columns=ATTRIBUTION_COLUMNS,
    )
    return {
        eurepoc.GLOBAL_NAME: rows.to_csv(index=False).encode(),
        eurepoc.ATTRIBUTION_NAME: attributed.to_csv(index=False).encode(),
    }


def selected(
    start,
    codes,
    attributions,
    names=None,
    end="Not available",
    starts=None,
    places=None,
):
    names = names or ";".join("name" for _ in codes.split(";"))
    return eurepoc.select_incidents(
        files(
            [(start, codes, names, end)],
            [(0, group) for group in [attributions] if group],
        ),
        starts or {},
        places or {},
    )


@pytest.mark.parametrize(
    ("start", "codes", "attributions", "expected"),
    [
        ("01.01.2022", "FR", [STATE], (1, 0, 0)),
        ("15.03.2023", "DE", [STATE], (1, 0, 0)),
        ("01.06.2023", "NATO", [STATE], (1, 0, 0)),
        ("01.06.2023", "FR", [], (1, 0, 0)),
        ("01.06.2023", "FR", [HIRE, STATE], (1, 0, 0)),
        ("01.06.2023", "FR", [CRIMINAL, STATE], (1, 0, 0)),
        ("01.06.2023", "US;DE", [STATE], (1, 0, 0)),
        ("31.12.2021", "FR", [STATE], (0, 0, 0)),
        ("01.06.2023", "EASTEU", [STATE], (0, 0, 0)),
        ("01.06.2023", "US", [STATE], (0, 0, 0)),
        ("Not available", "FR", [], (0, 1, 0)),
        ("01.06.2023", "FR", [CRIMINAL], (0, 0, 1)),
        ("01.06.2023", "FR", [HIRE], (0, 0, 1)),
    ],
    ids=[
        "limit-day",
        "later-date",
        "region-only",
        "no-attribution",
        "hire-with-state",
        "criminal-with-state",
        "mixed-countries",
        "day-before",
        "eastern-europe",
        "no-european-code",
        "no-start-date",
        "criminal",
        "hire-alone",
    ],
)
def test_scope_rule(start, codes, attributions, expected):
    result = selected(start, codes, attributions)
    assert (
        len(result.incidents),
        result.counts["no_date"],
        result.counts["every_initiator_excluded"],
    ) == expected


@pytest.mark.parametrize(
    ("attributions", "hire_excluded"),
    [
        ([HIRE, ("RU", "State", "Not available")], False),
        ([HIRE, ("US", "State", "Not available")], True),
        ([HIRE], True),
        ([("RU", "State affiliated actor", eurepoc.FOR_HIRE)], True),
    ],
    ids=["russian-state", "untracked-state", "alone", "self-link"],
)
def test_a_hire_row_is_kept_only_by_another_row_linked_to_a_state(
    attributions, hire_excluded
):
    rows = pd.DataFrame(attributions, columns=ATTRIBUTION_COLUMNS[1:])
    assert eurepoc.excluded_rows(rows)[0] is hire_excluded


def test_the_counts_split_the_incidents_by_reason():
    incidents = [
        ("01.06.2023", "FR", "France"),
        ("01.06.2023", "NATO", "NATO"),
        ("01.06.2023", "DE", "Germany"),
        ("Not available", "FR", "France"),
        ("01.06.2021", "FR", "France"),
    ]
    result = eurepoc.select_incidents(files(incidents, [(2, [CRIMINAL])]), {}, {})
    assert result.counts == {
        "no_date": 1,
        "in_scope": 3,
        "with_country": 2,
        "region_only": 1,
        "every_initiator_excluded": 1,
        "kept": 2,
    }
    assert list(result.incidents["incident_id"]) == ["0", "1"]


@pytest.mark.parametrize(
    ("receivers", "attribution", "message"),
    [
        (("ZZ", "Nowhere"), [], "unknown receiver code"),
        (("fr", "France"), [], "unknown receiver code"),
        (("FR;DE;IT", "France;Germany"), [], "3 receiver codes for 2 names"),
        (
            ("US", "United States"),
            [("RU", "Hunter", "Not available")],
            "initiator_category",
        ),
        (
            ("US", "United States"),
            [("RU", "State", "Plumber(s)")],
            "initiator_subcategory",
        ),
    ],
    ids=[
        "unknown-code",
        "lowercase-code",
        "more-codes",
        "unknown-category",
        "unknown-subcategory",
    ],
)
def test_unknown_input_stops_the_ingest(receivers, attribution, message):
    stored = files([("01.06.2023", *receivers)], [(0, attribution)])
    with pytest.raises(UserError, match=message):
        eurepoc.select_incidents(stored, {}, {})


def test_cells_stay_strings_and_na_is_namibia():
    cells = ["NA", "Not available", "Unknown", "Not attributed", "#N/A", ""]
    content = ("a\n" + "\n".join(f'"{cell}"' for cell in cells) + "\n").encode()
    assert eurepoc.read_csv(content)["a"].tolist() == cells


ATTRIBUTION_ROW = {
    "attribution_basis": "IT-security community attributes attacker",
    "attribution_type": "Technical report (e.g., by IT-companies, Citizen Lab, EFF)",
    "attribution_subtype": "Not available",
    "attributing_country": "Not available",
    "attributing_actor": "Not available",
    "attributing_company": "Not available",
    "settled_attribution": "True",
    "initiator_name": "Group A",
    "initiator_alpha_2": "RU",
    "initiator_category": "State",
    "initiator_subcategory": "Not available",
}
GOVERNMENT = "Attribution by receiver government / state entity"
POLITICAL = "Political statement / report (e.g., on government / state agency websites)"
MEDIA_AND_TECHNICAL = (
    "Statement in media report and political statement/technical report"
)


def attribution(*rows: dict) -> eurepoc.Attribution:
    """The attribution of one incident whose rows are `ATTRIBUTION_ROW` plus changes."""
    frame = pd.DataFrame(
        [{**ATTRIBUTION_ROW, **row} for row in rows], columns=list(ATTRIBUTION_ROW)
    )
    return eurepoc.incident_attribution(frame)


@pytest.mark.parametrize(
    ("changes", "level"),
    [
        ({"attribution_basis": GOVERNMENT}, "official"),
        (
            {
                "attribution_basis": "Receiver attributes attacker",
                "attribution_type": "Domestic legal action",
                "attribution_subtype": "Indictment",
            },
            "official",
        ),
        (
            {
                "attribution_basis": "Receiver attributes attacker",
                "attribution_type": "Domestic legal action",
                "attribution_subtype": "Lawsuit (by private actors)",
            },
            "assessed",
        ),
        ({"attribution_type": POLITICAL}, "official"),
        ({"attribution_basis": "Attacker confirms"}, "claimed"),
        ({}, "assessed"),
        (
            {
                "attribution_basis": "Media-based attribution",
                "attribution_type": MEDIA_AND_TECHNICAL,
            },
            "assessed",
        ),
    ],
    ids=[
        "government",
        "indictment",
        "lawsuit",
        "political-statement",
        "attacker-confirms",
        "it-security",
        "media-and-technical",
    ],
)
def test_the_level_of_one_row(changes, level):
    result = attribution(changes)
    assert result.level == level
    assert result.actors == ["RU"]
    assert result.attributed_by.endswith(eurepoc.SUFFIX)


@pytest.mark.parametrize(
    "changes",
    [
        {
            "initiator_category": "Not attributed",
            "initiator_alpha_2": "RU",
            "attribution_basis": "Media-based attribution",
        },
        {"initiator_subcategory": eurepoc.SUGGESTED},
        {"attribution_basis": "Not available", "attribution_type": POLITICAL},
        {"initiator_alpha_2": "Unknown"},
    ],
    ids=[
        "not-attributed-with-basis",
        "state-affiliation-suggested",
        "basis-not-available",
        "no-state",
    ],
)
def test_a_row_that_gives_no_state_has_no_attribution(changes):
    result = attribution(changes)
    assert (result.level, result.actors, result.attributed_by, result.initiators) == (
        "none",
        [],
        "",
        [],
    )


def test_an_incident_with_no_attribution_row_has_no_attribution():
    empty = pd.DataFrame(columns=list(ATTRIBUTION_ROW))
    assert eurepoc.incident_attribution(empty) == ("none", [], "", [])


UNSETTLED = {"settled_attribution": "False"}
CLAIM = {"attribution_basis": "Attacker confirms"}
OFFICIAL = {"attribution_basis": GOVERNMENT}


@pytest.mark.parametrize(
    ("rows", "level"),
    [
        ([{}, {**UNSETTLED, **OFFICIAL}], "assessed"),
        ([CLAIM, {}], "assessed"),
        ([{**UNSETTLED, **CLAIM}, {**UNSETTLED}], "assessed"),
        ([{"settled_attribution": ""}, CLAIM], "claimed"),
        (
            [
                UNSETTLED,
                {
                    **OFFICIAL,
                    "initiator_category": "Non-state-group",
                    "initiator_subcategory": eurepoc.FOR_HIRE,
                },
            ],
            "assessed",
        ),
        (
            [
                UNSETTLED,
                {
                    **OFFICIAL,
                    "initiator_category": "Non-state-group",
                    "initiator_subcategory": "Criminal(s)",
                },
            ],
            "assessed",
        ),
    ],
    ids=[
        "settled-beats-unsettled",
        "strongest-of-settled",
        "none-settled-uses-all",
        "empty-label-is-not-settled",
        "hack-for-hire-never-gives-the-level",
        "excluded-row-never-gives-the-level",
    ],
)
def test_the_rows_that_give_the_level_of_an_incident(rows, level):
    assert attribution(*rows).level == level


def test_the_actors_come_from_the_rows_that_have_the_level():
    result = attribution(
        {"initiator_alpha_2": "UA, CN"},
        {"initiator_alpha_2": "RU", **CLAIM},
        {"initiator_alpha_2": "RU, UA"},
    )
    assert result.actors == ["CN", "RU", "UA"]
    mixed = attribution(
        {"initiator_alpha_2": "UA"}, {"initiator_alpha_2": "RU", **CLAIM}
    )
    assert mixed.actors == ["UA"]


def test_the_initiator_names_come_from_the_rows_that_have_the_level():
    result = attribution(
        {"initiator_name": "Group A\u00a0"},
        {"initiator_name": "Group B", **CLAIM},
        {"initiator_name": "Group C"},
        {"initiator_name": "Group A"},
    )
    assert result.initiators == ["Group A", "Group C"]
    none = attribution({"initiator_category": "Not attributed"})
    assert none.level == "none"
    assert none.initiators == []


def test_the_note_on_the_country_of_origin():
    hacktivist = {
        "initiator_category": "Non-state-group",
        "initiator_subcategory": "Hacktivist(s)",
    }
    assert attribution(hacktivist).attributed_by.endswith(
        f", {eurepoc.ORIGIN_NOTE}, {eurepoc.SUFFIX}"
    )
    assert eurepoc.ORIGIN_NOTE not in attribution({}).attributed_by


def test_an_official_row_with_no_actor_is_named_by_its_basis():
    row = {"attribution_basis": GOVERNMENT, "attributing_country": "Germany"}
    france = {**row, "attributing_country": "France"}
    text = attribution(row, france).attributed_by
    assert text.startswith(eurepoc.BASIS_WORDS[GOVERNMENT])
    assert "France / Germany" in text


@pytest.mark.parametrize(
    "changes",
    [
        {"attributing_company": "Secret Corp"},
        {"attributing_company": "Secret Corp", **OFFICIAL},
    ],
    ids=["assessed", "official"],
)
def test_no_company_is_in_attributed_by(changes):
    assert "Secret Corp" not in attribution(changes).attributed_by


def test_the_office_texts_hold_no_separator():
    assert not [text for text in eurepoc.OFFICIAL_ACTORS.values() if "|" in text]


NSM = "National Security Authority (NSM; NOR)"


@pytest.mark.parametrize(
    ("actors", "expected"),
    [
        (["Donald Tusk (Prime Minister, Poland)"], "Prime Minister, Poland"),
        (
            ["Canadian Centre for Cyber Security (CCCS)"],
            "Canadian Centre for Cyber Security (CCCS)",
        ),
        ([NSM, "CERT Polska"], f"CERT Polska | {NSM}"),
    ],
    ids=["person", "body", "two-values-with-a-semicolon"],
)
def test_attributed_by_of_official_rows(actors, expected):
    rows = [{**OFFICIAL, "attributing_actor": actor} for actor in actors]
    text = attribution(*rows).attributed_by
    assert text == f"{expected}, {eurepoc.SUFFIX}"
    assert "Tusk" not in text


def test_an_unknown_official_value_stops_with_its_text():
    row = {**OFFICIAL, "attributing_actor": "Jane Doe (Minister of Nowhere)"}
    with pytest.raises(UserError, match="Jane Doe"):
        attribution(row)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"attribution_basis": "Seen on a wall"}, "attribution_basis"),
        ({"attribution_type": "Rumour"}, "attribution_type"),
        ({"attribution_subtype": "Duel"}, "attribution_subtype"),
        ({"initiator_alpha_2": "RU, ZZ"}, "initiator_alpha_2"),
        ({"initiator_alpha_2": "Not available"}, "initiator_alpha_2"),
        ({"settled_attribution": "Maybe"}, "settled_attribution"),
    ],
)
def test_an_unknown_label_stops_the_ingest(changes, message):
    with pytest.raises(UserError, match=message):
        attribution(changes)


def recorded() -> dict[str, bytes]:
    return {
        eurepoc.GLOBAL_NAME: (FIXTURES / "eurepoc_global_dataset.csv").read_bytes(),
        eurepoc.ATTRIBUTION_NAME: (
            FIXTURES / "eurepoc_attribution_dataset.csv"
        ).read_bytes(),
    }


@pytest.mark.parametrize(
    ("types", "category"),
    [
        ("Disruption", "service_disruption"),
        ("Data theft;Disruption", "service_disruption"),
        ("Data theft;Hijacking with Misuse", "data_theft_or_leak"),
        ("Hijacking with Misuse", "intrusion"),
        ("Disruption;Hijacking with Misuse;Ransomware", "service_disruption"),
        ("Not available", "undetermined_cyber_event"),
    ],
)
def test_the_category_follows_the_most_visible_effect(types, category):
    assert eurepoc.incident_category("1", types) == category


@pytest.mark.parametrize(
    ("types", "message"),
    [
        ("Ransomware", r"Incident 7: the incident_type 'Ransomware' gives no category"),
        ("Disruption;Defacement", "unknown incident_type"),
    ],
)
def test_a_type_with_no_category_stops_the_ingest(types, message):
    with pytest.raises(UserError, match=message):
        eurepoc.incident_category("7", types)


@pytest.mark.parametrize(
    ("day", "precision"),
    [("2024-01-01", "year"), ("2024-05-01", "month"), ("2024-05-02", "day")],
)
def test_the_date_precision_follows_the_first_of_the_period(day, precision):
    assert eurepoc.date_precision(pd.Timestamp(day).date()) == precision


def test_normalize_gives_the_rows_of_the_recorded_sample():
    rows = eurepoc.ADAPTER.normalize(recorded())
    assert set(rows["domain"]) == {"cyber"}
    assert set(rows["event_status"]) == {"confirmed"}
    assert rows["date"].str.fullmatch(r"\d{4}-\d{2}-\d{2}").all()
    assert set(rows["date_precision"]) <= {"year", "month", "day"}
    assert rows["lat"].isna().all()
    assert (rows["geo_precision"] == "region").eq(rows["countries"] == "").all()


def test_a_region_only_incident_has_no_country():
    rows = eurepoc.ADAPTER.normalize(recorded()).set_index("event_id")
    row = rows.loc["eurepoc:3908"]
    assert row["countries"] == ""
    assert row["geo_precision"] == "region"
    assert row["attribution"] == "none"


def test_a_row_with_several_receivers_lists_each_country_once():
    rows = eurepoc.ADAPTER.normalize(recorded()).set_index("event_id")
    row = rows.loc["eurepoc:4161"]
    assert row["countries"] == "DE;GB"
    assert row["geo_precision"] == "country"
    assert row["place"] == "Germany; United Kingdom; Europe (region)"


def test_the_attribution_of_an_incident_reaches_its_row():
    rows = eurepoc.ADAPTER.normalize(recorded()).set_index("event_id")
    assert rows.loc["eurepoc:1703", "attribution"] == "assessed"
    assert rows.loc["eurepoc:1703", "actors"] == "RU"
    assert rows.loc["eurepoc:3839", "attribution"] == "official"
    assert rows.loc["eurepoc:1703", "actor_name"] == "Killnet"
    assert pd.isna(rows.loc["eurepoc:4161", "actor_name"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("01.06.2024", ""),
        ("31.05.2024", ""),
        ("02.06.2024", "2024-06-02"),
        ("Not available", ""),
    ],
)
def test_the_end_date_is_kept_only_after_the_start(text, expected):
    assert eurepoc.end_date("1", text, date(2024, 6, 1)) == expected


def test_an_unreadable_end_date_stops_the_ingest():
    with pytest.raises(UserError, match="unreadable end_date"):
        eurepoc.end_date("1", "2024-06-02", date(2024, 6, 1))


def changed_incident_4039(column: str, change) -> pd.DataFrame:
    data = recorded()
    table = pd.read_csv(
        io.BytesIO(data[eurepoc.GLOBAL_NAME]), dtype=str, keep_default_na=False
    )
    row = table["incident_id"] == "4039"
    table.loc[row, column] = change(table.loc[row, column])
    data[eurepoc.GLOBAL_NAME] = table.to_csv(index=False).encode()
    return eurepoc.ADAPTER.normalize(data).set_index("event_id")


def test_the_title_loses_its_spaces():
    rows = changed_incident_4039("name", lambda cell: "  " + cell + " \t")
    assert rows.loc["eurepoc:4039", "title"] == (
        "Prorussian hacking group Indohaxsec based in Indonesia gained access to "
        "the network of the Federal Statistical Office of Germany and offered to "
        "sell stolen data for 250 USD on the darknet"
    )


def test_an_empty_link_gives_the_dataset_page():
    rows = changed_incident_4039("source_url", lambda cell: "")
    assert rows.loc["eurepoc:4039", "url"] == eurepoc.DOI_URL


def test_an_incident_of_type_not_available_gets_the_undetermined_category():
    data = recorded()
    table = pd.read_csv(
        io.BytesIO(data[eurepoc.GLOBAL_NAME]), dtype=str, keep_default_na=False
    )
    table.loc[table["incident_id"] == "3987", "incident_type"] = "Not available"
    data[eurepoc.GLOBAL_NAME] = table.to_csv(index=False).encode()
    rows = eurepoc.ADAPTER.normalize(data).set_index("event_id")
    assert rows.loc["eurepoc:3987", "category"] == "undetermined_cyber_event"
    assert rows.loc["eurepoc:3987", "domain"] == "cyber"
    assert rows.loc["eurepoc:4039", "category"] != "undetermined_cyber_event"


def test_updated_by_source_is_the_record_creation_time():
    stored = {eurepoc.RECORD_NAME: (FIXTURES / "eurepoc_record.json").read_bytes()}
    assert eurepoc.ADAPTER.updated_by_source(stored) == "2025-03-04T14:46:34Z"


def test_updated_by_source_is_none_without_the_record():
    assert eurepoc.ADAPTER.updated_by_source({}) is None


GROUPS = pd.DataFrame(
    {
        "actor": ["Alpha", "Delta", "Beta", "Gamma", "NoName057(16)"],
        "aliases": [["Alpha Bear"], ["Delta Crew"], ["Shared"], ["Shared"], []],
    }
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Alpha Bear < Parent Group", "Alpha"),
        ("Other/Delta Crew fka Old Name", "Delta"),
        ("Alpha Bear (Li Xiaoyu)", "Alpha"),
        ("Alpha Bear (Unit 1 (GRU), Centre)", "Alpha"),
        ("NoName057(16)", "NoName057(16)"),
        ("Shared", ""),
        ("Unknown Crew (Li Xiaoyu)", ""),
        ("Parent Group < Alpha Bear", ""),
        ("Other/\u00a0Alpha Bear\u00a0/ Another", "Alpha"),
        ("Alpha Bear\nDelta Crew\nAlpha Bear", "Alpha; Delta"),
        ("Alpha Bear\nShared", "Alpha"),
        ("", ""),
    ],
)
def test_the_raw_names_resolve_to_one_group_each(raw, expected):
    assert eurepoc.canonical_names(raw, actors.Lookup(GROUPS)) == expected


def start_file(tmp_path, *lines):
    path = tmp_path / "eurepoc_starts.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


HEADER = "incident_id,date,date_precision,reason"


def test_the_shipped_list_of_starts_dates_the_five_early_campaigns():
    table = eurepoc.ADAPTER.normalize(recorded()).set_index("event_id")
    got = {
        incident: tuple(table.loc[f"eurepoc:{incident}", ["date", "date_precision"]])
        for incident in ("1502", "2481", "3394", "2492", "1669")
    }
    assert got == {
        "1502": ("2021-05-01", "month"),
        "2481": ("2021-08-01", "month"),
        "3394": ("2020-06-01", "month"),
        "2492": ("2017-06-09", "day"),
        "1669": ("2022-10-01", "month"),
    }


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (["id,date,date_precision,reason"], r"eurepoc_starts.csv: the header"),
        ([HEADER, "1,,,why", "1,,,again"], r"line 3: the incident 1 is repeated"),
        ([HEADER, ",,,why"], r"line 2: an incident_id and a reason"),
        ([HEADER, "1,,,"], r"line 2: an incident_id and a reason"),
        ([HEADER, "1,2022-10-01,,why"], r"line 2: date and date_precision go together"),
        ([HEADER, "1,,month,why"], r"line 2: date and date_precision go together"),
        ([HEADER, "1,01.10.2022,month,why"], r"line 2: unreadable date"),
        ([HEADER, "1,2022-10-01,week,why"], r"line 2: unknown date_precision"),
        ([HEADER, "1,2022-10-15,month,why"], r"line 2: the date must be the first"),
        ([HEADER, "1,2022-02-01,year,why"], r"line 2: the date must be the first"),
        ([HEADER, "1,,why"], r"line 2: 4 columns"),
    ],
)
def test_a_bad_line_of_the_list_of_starts_stops_with_the_file_and_the_line(
    tmp_path, lines, message
):
    with pytest.raises(UserError, match=message):
        eurepoc.read_starts(start_file(tmp_path, *lines))


def test_a_missing_list_of_starts_stops(tmp_path):
    with pytest.raises(UserError, match="no_such.csv is missing"):
        eurepoc.read_starts(tmp_path / "no_such.csv")


def test_an_unknown_incident_of_the_list_stops_with_the_file_and_the_line():
    starts = {"9": eurepoc.Start(None, "", "eurepoc_starts.csv line 4")}
    with pytest.raises(UserError, match=r"eurepoc_starts.csv line 4: .*incident 9"):
        selected("01.06.2023", "FR", [], starts=starts)


@pytest.mark.parametrize(
    ("start", "replaced", "day", "precision"),
    [
        ("01.05.2021", None, "2021-05-01", "month"),
        ("09.06.2017", None, "2017-06-09", "day"),
        ("01.01.2001", date(2022, 10, 1), "2022-10-01", "month"),
    ],
    ids=["listed-month", "listed-day", "date-replaced"],
)
def test_a_listed_incident_before_the_scope_is_kept_with_its_own_date(
    start, replaced, day, precision
):
    starts = {
        "0": eurepoc.Start(
            replaced, "month" if replaced else "", "eurepoc_starts.csv line 2"
        )
    }
    result = selected(start, "FR", [], starts=starts)
    assert len(result.incidents) == 1
    assert result.incidents.loc[0, "event_date"] == day
    assert result.incidents.loc[0, "event_precision"] == precision


@pytest.mark.parametrize(
    ("end", "day"),
    [("19.11.2024", "2024-11-01"), ("30.01.2023", "2023-01-01")],
    ids=["end-month", "january-is-a-month"],
)
def test_an_incident_with_no_start_takes_the_month_of_its_end_date(end, day):
    result = selected("Not available", "FR", [], end=end)
    assert len(result.incidents) == 1
    assert result.incidents.loc[0, "event_date"] == day
    assert result.incidents.loc[0, "event_precision"] == "month"


@pytest.mark.parametrize(
    ("end", "date_", "end_date"),
    [
        ("30.01.2023", "2023-01-01", "2023-01-30"),
        ("01.06.2023", "2023-06-01", None),
    ],
    ids=["end-after-the-month-start", "end-on-the-month-start"],
)
def test_the_end_date_column_of_an_incident_with_no_start(end, date_, end_date):
    data = recorded()
    table = pd.read_csv(
        io.BytesIO(data[eurepoc.GLOBAL_NAME]), dtype=str, keep_default_na=False
    )
    row = table["incident_id"] == "4039"
    table.loc[row, ["start_date", "end_date"]] = ["Not available", end]
    data[eurepoc.GLOBAL_NAME] = table.to_csv(index=False).encode()
    found = eurepoc.ADAPTER.normalize(data).set_index("event_id").loc["eurepoc:4039"]
    assert (found["date"], found["date_precision"]) == (date_, "month")
    assert found["end_date"] == (end_date or "")


def test_an_unlisted_incident_that_starts_before_the_scope_stays_out_whatever_its_end():
    assert len(selected("01.05.2017", "FR", [], end="01.03.2024").incidents) == 0


def place(code, name, where="cyber_places.csv line 2"):
    return curation.Place(code, name, where)


@pytest.mark.parametrize(
    ("code", "name", "countries", "place_text", "precision"),
    [
        ("EUROPE", "Southern Europe", "", "Southern Europe", "region"),
        ("FR", "France", "FR", "France", "country"),
    ],
    ids=["area", "state"],
)
def test_a_listed_incident_with_no_european_code_takes_the_place_of_the_list(
    tmp_path, code, name, countries, place_text, precision
):
    data = recorded()
    table = pd.read_csv(
        io.BytesIO(data[eurepoc.GLOBAL_NAME]), dtype=str, keep_default_na=False
    )
    table.loc[table["incident_id"] == "4039", "receiver_country_alpha_2_code"] = "#N/A"
    data[eurepoc.GLOBAL_NAME] = table.to_csv(index=False).encode()
    path = tmp_path / "cyber_places.csv"
    path.write_text(
        f"event_id,code,place,reason\neurepoc:4039,{code},{name},why\n",
        encoding="utf-8",
    )
    frame = eurepoc.EuRepoCSource(places_path=path).normalize(data)
    row = frame.set_index("event_id").loc["eurepoc:4039"]
    assert (row["countries"], row["place"], row["geo_precision"]) == (
        countries,
        place_text,
        precision,
    )


def test_a_listed_incident_is_still_dropped_by_the_filters():
    places = {"eurepoc:0": place("EUROPE", "Europe")}
    assert len(selected("31.12.2021", "#N/A", [STATE], places=places).incidents) == 0
    assert len(selected("01.06.2023", "#N/A", [CRIMINAL], places=places).incidents) == 0
    assert len(selected("01.06.2023", "#N/A", [STATE], places=places).incidents) == 1


def test_the_source_wins_over_a_line_for_an_incident_with_a_european_code(caplog):
    places = {"eurepoc:0": place("EUROPE", "Europe", "cyber_places.csv line 7")}
    with caplog.at_level("WARNING", logger=eurepoc.__name__):
        result = selected("01.06.2023", "PL", [STATE], places=places)
    assert result.incidents.loc[0, "list_place"] == ""
    assert "cyber_places.csv line 7" in caplog.text


def test_a_line_for_an_incident_that_the_source_does_not_have_stops():
    places = {"eurepoc:9": place("EUROPE", "Europe", "cyber_places.csv line 4")}
    with pytest.raises(UserError, match=r"cyber_places.csv line 4: .*incident 9"):
        selected("01.06.2023", "PL", [STATE], places=places)


def test_the_shipped_places_publish_the_two_listed_incidents_with_their_area():
    table = eurepoc.ADAPTER.normalize(recorded()).set_index("event_id")
    got = {
        incident: tuple(table.loc[f"eurepoc:{incident}", ["countries", "place"]])
        for incident in ("2036", "4061")
    }
    assert got == {"2036": ("", "Europe"), "4061": ("FR", "France")}
