"""The CEDB adapter on a written sample of the workbook and a recorded page."""

import io
import zipfile
from datetime import datetime

import openpyxl
import pandas as pd
import pytest
from conftest import FIXTURES

from tracker import schema
from tracker.errors import UserError
from tracker.reference import actors
from tracker.sources import cedb

pytestmark = pytest.mark.disable_socket

PAGE = (FIXTURES / "cedb_page.html").read_text()
WORKBOOK_URL = (
    "https://gotech.umd.edu/sites/default/files/2026-11/"
    "Cyber%20Events%20Database%20-%202014-October2026.xlsx"
)

BASE_ROW = {
    "slug": "AAAAAAAAAAAAAAA1",
    "event_date": datetime(2023, 5, 17),
    "actor": "NA",
    "actor_type": "Hacktivist",
    "country": "Poland",
    "country_iso3": "POL",
    "description": "None",
    "actor_country_iso3": "Undetermined",
}

SUFFIX = "as recorded in the Cyber Events Database (C. Harry and N. Gallagher)"
ORIGIN = "the state being the country of origin of the group"


def sheet_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {name: "NA" for name in sorted(cedb.SOURCE_COLUMNS)}
    row.update(BASE_ROW)
    row.update(changes)
    return row


def workbook(
    rows: list[dict[str, object]],
    columns: list[str] | None = None,
) -> bytes:
    """Write a workbook anew: no creator (see `with_core`)."""
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = cedb.SHEET
    names = columns or sorted(cedb.SOURCE_COLUMNS)
    sheet.append(names)
    for row in rows:
        sheet.append([row.get(name, "NA") for name in names])
    book.properties.creator = None
    book.properties.lastModifiedBy = None
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def slugs(rows: list[dict[str, object]]) -> list[str]:
    return list(cedb.read_rows({cedb.WORKBOOK_NAME: workbook(rows)}, {}).kept["slug"])


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"event_date": datetime(2022, 1, 1)}, ["AAAAAAAAAAAAAAA1"]),
        ({"actor_type": "Nation-State"}, ["AAAAAAAAAAAAAAA1"]),
        ({"actor_type": "Nation-state"}, ["AAAAAAAAAAAAAAA1"]),
        ({"actor_type": "Undetermined"}, ["AAAAAAAAAAAAAAA1"]),
        (
            {"country": "European Union", "country_iso3": "Undetermined"},
            ["AAAAAAAAAAAAAAA1"],
        ),
        ({"country": "Kosovo", "country_iso3": "Undetermined"}, ["AAAAAAAAAAAAAAA1"]),
        ({"event_date": datetime(2021, 12, 31)}, []),
        ({"actor_type": "Criminal"}, []),
        ({"actor_type": "Terrorist"}, []),
        ({"actor_type": "Hobbyist"}, []),
        ({"country": "Japan", "country_iso3": "JPN"}, []),
        ({"country": "Undetermined", "country_iso3": "Undetermined"}, []),
    ],
)
def test_scope_keeps_or_drops(changes, expected):
    assert slugs([sheet_row(**changes)]) == expected


def test_target_codes_and_counts():
    rows = [
        sheet_row(slug="a"),
        sheet_row(slug="b", country="European Union", country_iso3="Undetermined"),
        sheet_row(slug="c", country="Kosovo", country_iso3="Undetermined"),
        sheet_row(slug="d", actor_type="Criminal"),
        sheet_row(slug="e", event_date=datetime(2021, 12, 31)),
        sheet_row(
            slug="f",
            country="Japan",
            country_iso3="JPN",
            event_date=datetime(2015, 1, 1),
        ),
    ]
    selection = cedb.read_rows({cedb.WORKBOOK_NAME: workbook(rows)}, {})
    assert dict(zip(selection.kept["slug"], selection.kept["country_code"])) == {
        "a": "PL",
        "b": "",
        "c": "XK",
    }
    assert selection.in_scope == {"Hacktivist": 3, "Criminal": 1}
    assert selection.dropped == {
        "before 2022": 1,
        "actor type Criminal": 1,
        "not European": 1,
    }


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([{"country": "Atlantis", "country_iso3": "Undetermined"}], "Atlantis"),
        ([{"country": "Nowhere", "country_iso3": "ZZZ"}], "ZZZ"),
        ([{"actor_type": "Wizard"}], "Wizard"),
        ([{"actor_type": "Language Model", "slug": "LLMSLUG000000001"}], "LLMSLUG"),
        ([{"slug": ""}], "empty slug"),
        ([{"slug": "SAME"}, {"slug": "SAME"}], "SAME"),
        (
            [{"actor_type": "Wizard", "country": "Japan", "country_iso3": "JPN"}],
            "Wizard",
        ),
        (
            [
                {"slug": "SAME"},
                {"slug": "SAME", "country": "Japan", "country_iso3": "JPN"},
            ],
            "SAME",
        ),
    ],
)
def test_scope_stops(rows, message):
    with pytest.raises(UserError, match=message):
        slugs([sheet_row(**changes) for changes in rows])


def test_slug_repeated_on_dropped_rows_only_warns(caplog):
    japan = {"country": "Japan", "country_iso3": "JPN"}
    rows = [
        sheet_row(slug="KEPT"),
        sheet_row(slug="SAME", **japan),
        sheet_row(slug="SAME", actor_type="Criminal", **japan),
    ]
    with caplog.at_level("WARNING", logger="tracker.sources.cedb"):
        assert slugs(rows) == ["KEPT"]
    assert "SAME" in caplog.text


def test_slug_on_three_rows_with_one_kept_stops():
    japan = {"country": "Japan", "country_iso3": "JPN"}
    rows = [sheet_row(slug="SAME", **japan)] * 2 + [sheet_row(slug="SAME")]
    with pytest.raises(UserError, match="SAME"):
        slugs(rows)


def test_language_model_out_of_scope_does_not_stop():
    row = sheet_row(actor_type="Language Model", country="Japan", country_iso3="JPN")
    assert slugs([row]) == []


@pytest.mark.parametrize(
    ("remove", "add", "message"),
    [
        ({"original_method"}, set(), "missing.*original_method"),
        (set(), {"new_flag"}, "New columns.*new_flag"),
    ],
)
def test_header_change_stops(remove, add, message):
    columns = sorted(cedb.SOURCE_COLUMNS - remove | add)
    with pytest.raises(UserError, match=message):
        cedb.read_workbook(workbook([sheet_row(new_flag="x")], columns))


def test_header_order_is_free():
    columns = sorted(cedb.SOURCE_COLUMNS, reverse=True)
    assert len(cedb.read_workbook(workbook([sheet_row()], columns))) == 1


def test_na_and_none_stay_text():
    frame = cedb.read_workbook(workbook([sheet_row()]))
    assert frame.loc[0, "actor"] == "NA"
    assert frame.loc[0, "description"] == "None"


@pytest.mark.parametrize(
    "page",
    [
        PAGE,
        (
            '<a href="\n  /sites/default/files/2026-11/'
            "Cyber%20Events%20Database%20-%202014-October2026.xlsx  \n  "
            '">File</a>'
        ),
    ],
)
def test_workbook_url_from_relative_href_with_white_space(page):
    assert cedb.workbook_url(page) == WORKBOOK_URL


@pytest.mark.parametrize(
    ("page", "message"),
    [
        ("<a href='/about'>About</a>", "none"),
        (
            "<a href='/a.xlsx'>a</a><a href=' /b.xlsx '>b</a>",
            "a.xlsx.*b.xlsx",
        ),
    ],
)
def test_workbook_url_stops(page, message):
    with pytest.raises(UserError, match=message):
        cedb.workbook_url(page)


def test_extract_downloads_the_linked_workbook(serve_http):
    serve_http({cedb.PAGE_URL: PAGE.encode(), WORKBOOK_URL: (b"xlsx", 203)})
    [payload] = cedb.ADAPTER.extract()
    assert (payload.name, payload.url, payload.content, payload.status) == (
        cedb.WORKBOOK_NAME,
        WORKBOOK_URL,
        b"xlsx",
        203,
    )


def with_core(content: bytes, properties: str) -> bytes:
    """Replace `docProps/core.xml` of a workbook by a written one."""
    xml = (
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/'
        '2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/">'
        + properties
        + "</cp:coreProperties>"
    )
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(content)) as source,
        zipfile.ZipFile(out, "w") as target,
    ):
        for item in source.infolist():
            data = (
                xml.encode()
                if item.filename == cedb.CORE_PROPERTIES
                else source.read(item)
            )
            target.writestr(item, data)
    return out.getvalue()


@pytest.mark.parametrize(
    ("properties", "expected"),
    [
        (
            (
                "<dcterms:created>2014-01-01T00:00:00Z</dcterms:created>"
                "<dcterms:modified>2026-11-18T21:56:27Z</dcterms:modified>"
            ),
            "2026-11-18T21:56:27Z",
        ),
        ("<dcterms:created>2014-01-01T00:00:00Z</dcterms:created>", None),
    ],
)
def test_updated_by_source_reads_the_modified_property(properties, expected):
    files = {cedb.WORKBOOK_NAME: with_core(workbook([sheet_row()]), properties)}
    assert cedb.ADAPTER.updated_by_source(files) == expected


@pytest.mark.parametrize(
    ("actor_type", "iso3", "expected"),
    [
        ("Nation-State", "RUS", ("RU", "assessed", f"Media and web sources, {SUFFIX}")),
        (
            "Hacktivist",
            "RUS",
            ("RU", "assessed", f"Media and web sources, {ORIGIN}, {SUFFIX}"),
        ),
        (
            "Undetermined",
            "CHN",
            ("CN", "assessed", f"Media and web sources, {ORIGIN}, {SUFFIX}"),
        ),
        ("Nation-State", "Undetermined", ("", "none", "")),
        ("Nation-state", "ITA", ("IT", "assessed", f"Media and web sources, {SUFFIX}")),
    ],
)
def test_attribution_of_kept_rows(actor_type, iso3, expected):
    row = sheet_row(actor_type=actor_type, actor_country_iso3=iso3)
    kept = cedb.read_rows({cedb.WORKBOOK_NAME: workbook([row])}, {}).kept
    assert tuple(kept.loc[0, ["actors", "attribution", "attributed_by"]]) == expected


@pytest.mark.parametrize("iso3", ["ZZZ", ""])
def test_unknown_actor_country_stops(iso3):
    rows = [sheet_row(actor_country_iso3=iso3, slug="BADSLUG000000001")]
    with pytest.raises(UserError, match="BADSLUG000000001"):
        slugs(rows)


def normalized(**changes: object) -> pd.DataFrame:
    row = sheet_row(**{"event_type": "Disruptive", "industry": "Energy", **changes})
    return cedb.ADAPTER.normalize({cedb.WORKBOOK_NAME: workbook([row])})


def only(**changes: object) -> dict[str, object]:
    [row] = normalized(**changes).to_dict("records")
    return row


def test_normalize_row_follows_the_schema():
    frame = normalized(
        slug="AbCd000000000001", event_subtype="Defacement,Other", source_url="NA"
    )
    schema.validate(frame)
    row = frame.iloc[0]
    assert row["event_id"] == "cedb:AbCd000000000001"
    assert (row["source"], row["domain"], row["event_status"]) == (
        "cedb",
        "cyber",
        "confirmed",
    )
    assert (row["date"], row["end_date"], row["date_precision"]) == (
        "2023-05-17",
        "",
        "day",
    )
    assert (row["countries"], row["place"], row["geo_precision"]) == (
        "PL",
        "Poland",
        "country",
    )
    assert row["subcategory"] == "Defacement,Other"
    assert pd.isna(row["lat"]) and pd.isna(row["lon"])
    assert row["drone_presence"] is None and row["actor_name"] is None


def test_european_union_row_is_a_region_row():
    row = only(country="European Union", country_iso3="Undetermined")
    assert (row["countries"], row["place"], row["geo_precision"]) == (
        "",
        "European Union",
        "region",
    )


@pytest.mark.parametrize(
    ("actor_type", "iso3", "expected"),
    [
        (
            "Nation-State",
            "RUS",
            ("RU", "assessed", f"Media and web sources, {SUFFIX}", "SVR (COZYBEAR)"),
        ),
        ("Hacktivist", "Undetermined", ("", "none", "", None)),
    ],
    ids=["raw value kept for the build", "no attribution, no name"],
)
def test_normalize_keeps_the_raw_actor_value_unless_there_is_no_attribution(
    actor_type, iso3, expected
):
    row = only(actor="SVR (COZYBEAR)", actor_type=actor_type, actor_country_iso3=iso3)
    assert (
        row["actors"],
        row["attribution"],
        row["attributed_by"],
        row["actor_name"],
    ) == expected


@pytest.mark.parametrize(
    ("event_type", "category"),
    [
        ("Disruptive", "service_disruption"),
        ("Mixed", "service_disruption"),
        ("Exploitive", "data_theft_or_leak"),
        ("Undetermined", "undetermined_cyber_event"),
    ],
)
def test_category_from_event_type(event_type, category):
    assert only(event_type=event_type)["category"] == category


def test_unknown_event_type_stops():
    with pytest.raises(UserError, match="BADSLUG000000001"):
        normalized(event_type="disruptive", slug="BADSLUG000000001")


@pytest.mark.parametrize(
    ("cell", "url"),
    [
        ("https://a.example/x?y=1", "https://a.example/x?y=1"),
        ("http://a.example/x; https://b.example/y", "http://a.example/x"),
        ("https://a.example/x, https://b.example/y", "https://a.example/x"),
        ("https://a.example/x (accessed in May)", "https://a.example/x"),
        ('Read <a href="https://a.example/x">here</a>', "https://a.example/x"),
        ("see 'https://a.example/x' now", "https://a.example/x"),
        ("NA", cedb.HOME_URL),
        ("ftp://a.example/x", cedb.HOME_URL),
        ("HTTPS://a.example/x", cedb.HOME_URL),
    ],
)
def test_url_is_the_first_link(cell, url):
    assert only(source_url=cell)["url"] == url


GARBLED = "The groupâ€™s site\nwas down "
GARBLED_TWICE = (
    GARBLED.encode("utf-8").decode("cp1252").encode("utf-8").decode("cp1252")
)


@pytest.mark.parametrize(
    ("actor", "description", "title"),
    [
        ("Undetermined", "A site was down", "A site was down"),
        ("Undetermined", "A site\nwas\r\ndown\rtoday", "A site was down today"),
        ("Undetermined", "  padded  ", "padded"),
        ("Undetermined", GARBLED, "The group’s site was down"),
        ("Undetermined", GARBLED_TWICE, "The group’s site was down"),
        ("Undetermined", "café Ã left", "café Ã left"),
        ("Undetermined", "x â€ yœ", "x â€ yœ"),
        ("Undetermined", "itÃ¢â‚¬â„¢s cafÃ©", "itÃ¢â‚¬â„¢s cafÃ©"),
        (
            "Made-up Crew 7",
            "A site was down",
            "Disruptive cyber event against Energy in Poland",
        ),
        (
            "undetermined",
            "A site was down",
            "Disruptive cyber event against Energy in Poland",
        ),
        (
            "Undetermined ",
            "A site was down",
            "Disruptive cyber event against Energy in Poland",
        ),
        ("", "A site was down", "Disruptive cyber event against Energy in Poland"),
    ],
)
def test_title_of_listed_and_other_actors(actor, description, title):
    assert only(actor=actor, description=description)["title"] == title


@pytest.mark.parametrize(
    ("industry", "title"),
    [
        (
            "Public Administration",
            "Disruptive cyber event against Public Administration in Poland",
        ),
        ("Undetermined", "Disruptive cyber event in Poland"),
    ],
)
def test_built_title_uses_event_type_industry_and_country(industry, title):
    frame = cedb.ADAPTER.normalize(
        {
            cedb.WORKBOOK_NAME: workbook(
                [sheet_row(event_type="Disruptive", industry=industry, actor="Made-up")]
            )
        }
    )
    assert frame.loc[0, "title"] == title


def test_date_cell_that_is_not_a_date_stops():
    with pytest.raises(UserError, match="BADSLUG000000001"):
        normalized(event_date="last week", slug="BADSLUG000000001")


def write_list(tmp_path, text: str):
    path = tmp_path / "cedb_title_actors.csv"
    path.write_text(text, encoding="utf-8", newline="")
    return path


def test_title_actors_are_read_exactly(tmp_path):
    path = write_list(
        tmp_path,
        'actor\nNoName057(16)\nNoname057(16)\n"SVR (A, B)"\nPeople\'s Army\n'
        '"SVR (A, B)"\n"Crew X "\n',
    )
    assert cedb.read_title_actors(path) == {
        "NoName057(16)",
        "Noname057(16)",
        "SVR (A, B)",
        "People's Army",
        "Crew X ",
    }


def test_missing_list_stops_and_names_the_file(tmp_path):
    with pytest.raises(UserError, match="cedb_title_actors.csv"):
        cedb.read_title_actors(tmp_path / "cedb_title_actors.csv")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("name\nA\n", r"cedb_title_actors\.csv.*header"),
        ("actor\nA\n\nB\n", r"cedb_title_actors\.csv line 3"),
        ("actor\nA\n  \n", r"cedb_title_actors\.csv line 3"),
        ("actor\nA,B\n", r"cedb_title_actors\.csv line 2"),
    ],
)
def test_broken_list_stops_and_names_file_and_line(tmp_path, text, message):
    with pytest.raises(UserError, match=message):
        cedb.read_title_actors(write_list(tmp_path, text))


def test_attribution_check_skips_rows_that_are_not_kept():
    assert slugs([sheet_row(actor_country_iso3="ZZZ", actor_type="Criminal")]) == []


PITFALL = "Ministry of Intelligence and Security (MOIS) (EUROPIUM / Homeland Justice)"


@pytest.mark.parametrize(
    ("raw", "names", "parts"),
    [
        ("Killnet", ["Killnet"], [["Killnet"]]),
        ("SVR (COZYBEAR)", ["SVR (COZYBEAR)"], [["SVR", "COZYBEAR"]]),
        ("NoName057(16)", ["NoName057(16)"], [["NoName057", "16"]]),
        ("Killnet,XakNet", ["Killnet,XakNet"], [["Killnet,XakNet"]]),
        (
            "Ministry of State Security (MSS)(APT31)",
            ["Ministry of State Security (MSS)(APT31)"],
            [["Ministry of State Security", "MSS", "APT31"]],
        ),
        (
            "Ministry of State Security (MSS) (Salt Typhoon)",
            ["Ministry of State Security (MSS) (Salt Typhoon)"],
            [["Ministry of State Security", "MSS", "Salt Typhoon"]],
        ),
        (
            "SVR (Midnight Blizzard,APT29,NOBELIUM)",
            ["SVR (Midnight Blizzard,APT29,NOBELIUM)"],
            [["SVR", "Midnight Blizzard", "APT29", "NOBELIUM"]],
        ),
        (
            "Sandworm (APT44 a.k.a. Seashell Blizzard)",
            ["Sandworm (APT44 a.k.a. Seashell Blizzard)"],
            [["Sandworm", "APT44", "Seashell Blizzard"]],
        ),
        ("Killnet and XakNet", ["Killnet", "XakNet"], [["Killnet"], ["XakNet"]]),
        ("Killnet / XakNet", ["Killnet", "XakNet"], [["Killnet"], ["XakNet"]]),
        (
            PITFALL,
            [
                "Ministry of Intelligence",
                "Security (MOIS) (EUROPIUM / Homeland Justice)",
            ],
            [
                ["Ministry of Intelligence"],
                ["Security", "MOIS", "EUROPIUM / Homeland Justice"],
            ],
        ),
        (
            "Cyber Av\u00c3\u00a9ngers (IRGC)",
            ["Cyber Av\u00e9ngers (IRGC)"],
            [["Cyber Av\u00e9ngers", "IRGC"]],
        ),
    ],
    ids=[
        "plain group",
        "agency and group",
        "parenthesis with no space",
        "comma outside a parenthesis",
        "two parentheses with no space between",
        "two parentheses",
        "comma list",
        "a.k.a.",
        "joined by and",
        "joined by slash",
        "and inside an agency name",
        "wrong code page",
    ],
)
def test_actor_value_splits_into_names_and_parts(raw, names, parts):
    assert cedb.split_names(raw) == names
    assert [cedb.name_parts(name) for name in names] == parts


LOOKUP = actors.Lookup(
    pd.DataFrame(
        {
            "actor": ["APT29", "Killnet", "XakNet"],
            "aliases": [["COZYBEAR"], [], []],
        }
    )
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("SVR (COZYBEAR)", "APT29"),
        ("SVR (Midnight Blizzard,cozybear,NOBELIUM)", "APT29"),
        ("Killnet and XakNet", "Killnet; XakNet"),
        ("Killnet and Unknown Crew", "Killnet"),
        (PITFALL, ""),
        ("Ministry of Intelligence and Security (MOIS) (Killnet)", "Killnet"),
        ("", ""),
    ],
)
def test_actor_value_resolves_to_one_group_per_name_or_to_nothing(raw, expected):
    assert cedb.canonical_names(raw, LOOKUP) == expected


@pytest.mark.parametrize(
    ("iso3", "country", "state"),
    [
        ("GRL", "Greenland", "DK"),
        ("GIB", "Gibraltar", "GB"),
        ("IMN", "Isle of Man", "GB"),
        ("GGY", "Guernsey", "GB"),
    ],
)
def test_a_target_in_a_territory_counts_in_its_state_and_keeps_the_source_name(
    iso3, country, state
):
    row = only(country=country, country_iso3=iso3)
    assert (row["countries"], row["place"], row["geo_precision"]) == (
        state,
        country,
        "country",
    )


def places_source(tmp_path, *lines: str):
    path = tmp_path / "cyber_places.csv"
    path.write_text(
        "\n".join(["event_id,code,place,reason", *lines, ""]), encoding="utf-8"
    )
    return cedb.CedbSource(places_path=path)


NO_TARGET = {"country": "Undetermined", "country_iso3": "Undetermined"}


def normalized_with(source, **changes: object) -> pd.DataFrame:
    row = sheet_row(
        **{
            "event_type": "Disruptive",
            "industry": "Energy",
            "slug": "LISTED",
            **NO_TARGET,
            **changes,
        }
    )
    return source.normalize({cedb.WORKBOOK_NAME: workbook([row])})


@pytest.mark.parametrize(
    ("code", "name", "countries", "geo"),
    [
        ("EUROPE", "Southern Europe", "", "region"),
        ("EU", "European Union", "", "region"),
        ("FR", "France", "FR", "country"),
    ],
)
def test_a_row_with_no_target_takes_the_place_of_the_list_also_in_its_built_title(
    tmp_path, code, name, countries, geo
):
    source = places_source(tmp_path, f"cedb:LISTED,{code},{name},why")
    [row] = normalized_with(source, actor="Made-up").to_dict("records")
    assert (row["countries"], row["place"], row["geo_precision"]) == (
        countries,
        name,
        geo,
    )
    assert row["title"] == f"Disruptive cyber event against Energy in {name}"


@pytest.mark.parametrize(
    "changes",
    [{"event_date": datetime(2021, 12, 31)}, {"actor_type": "Criminal"}, {}],
    ids=["before-2022", "criminal", "listed-and-kept"],
)
def test_a_listed_row_still_goes_through_the_date_and_the_actor_type(tmp_path, changes):
    source = places_source(tmp_path, "cedb:LISTED,EUROPE,Europe,why")
    kept = len(normalized_with(source, **changes))
    assert kept == (0 if changes else 1)


def test_a_row_with_no_target_and_no_line_stays_out(tmp_path):
    source = places_source(tmp_path, "cedb:OTHER,EUROPE,Europe,why")
    assert len(normalized_with(source)) == 0


def test_the_source_wins_over_a_line_and_the_log_names_the_line(tmp_path, caplog):
    source = places_source(tmp_path, "cedb:LISTED,EUROPE,Europe,why")
    with caplog.at_level("WARNING", logger=cedb.__name__):
        frame = normalized_with(source, country="Poland", country_iso3="POL")
    assert (frame.loc[0, "countries"], frame.loc[0, "place"]) == ("PL", "Poland")
    assert "cyber_places.csv line 2" in caplog.text


def test_a_line_for_a_row_that_the_workbook_no_longer_has_warns_and_goes_on(
    tmp_path, caplog
):
    source = places_source(tmp_path, "cedb:GONE,EUROPE,Europe,why")
    with caplog.at_level("WARNING", logger=cedb.__name__):
        frame = normalized_with(source, country="Poland", country_iso3="POL")
    assert len(frame) == 1
    assert "cyber_places.csv line 2" in caplog.text
    assert "cedb:GONE" in caplog.text
