"""The CEDB adapter on a written sample of the workbook and a recorded page."""

import io
import zipfile
from datetime import datetime

import openpyxl
import pandas as pd
import pytest
from conftest import FIXTURES

from tracker import actors, cedb, schema
from tracker.errors import UserError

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
    return list(cedb.read_rows({cedb.WORKBOOK_NAME: workbook(rows)}).kept["slug"])


@pytest.mark.parametrize(
    ("changes", "kept"),
    [
        ({"event_date": datetime(2022, 1, 1)}, True),
        ({"actor_type": "Nation-State"}, True),
        ({"actor_type": "Nation-state"}, True),
        ({"actor_type": "Undetermined"}, True),
        ({"country": "European Union", "country_iso3": "Undetermined"}, True),
        ({"country": "Kosovo", "country_iso3": "Undetermined"}, True),
        ({"event_date": datetime(2021, 12, 31)}, False),
        ({"actor_type": "Criminal"}, False),
        ({"actor_type": "Terrorist"}, False),
        ({"actor_type": "Hobbyist"}, False),
        ({"country": "Japan", "country_iso3": "JPN"}, False),
        ({"country": "Undetermined", "country_iso3": "Undetermined"}, False),
        ({"country": "Saint Thomas", "country_iso3": "Undetermined"}, False),
        ({"country": "Micronesia", "country_iso3": "Undetermined"}, False),
    ],
)
def test_scope_keeps_or_drops(changes, kept):
    assert slugs([sheet_row(**changes)]) == (["AAAAAAAAAAAAAAA1"] if kept else [])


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
    selection = cedb.read_rows({cedb.WORKBOOK_NAME: workbook(rows)})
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
        (
            [{"actor_type": "Large Language Model", "slug": "LLMSLUG000000002"}],
            "LLMSLUG000000002",
        ),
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


def test_language_model_out_of_scope_does_not_stop():
    row = sheet_row(actor_type="Language Model", country="Japan", country_iso3="JPN")
    assert slugs([row]) == []


@pytest.mark.parametrize(
    ("drop", "add", "message"),
    [
        ("original_method", None, "missing.*original_method"),
        (None, "new_flag", "New columns.*new_flag"),
    ],
)
def test_header_change_stops(drop, add, message):
    columns = sorted(cedb.SOURCE_COLUMNS - {drop} | ({add} if add else set()))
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


def test_extract_downloads_the_linked_workbook(monkeypatch):
    served = {cedb.PAGE_URL: (PAGE.encode(), 200), WORKBOOK_URL: (b"xlsx", 200)}
    monkeypatch.setattr(cedb, "download", lambda url: served[url])
    [payload] = cedb.extract()
    assert (payload.name, payload.url, payload.content) == (
        cedb.WORKBOOK_NAME,
        WORKBOOK_URL,
        b"xlsx",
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
        (
            "<dcterms:modified>2026-11-18T23:56:27+02:00</dcterms:modified>",
            "2026-11-18T21:56:27Z",
        ),
        ("<dcterms:created>2014-01-01T00:00:00Z</dcterms:created>", None),
    ],
)
def test_updated_by_source_reads_the_modified_property(properties, expected):
    files = {cedb.WORKBOOK_NAME: with_core(workbook([sheet_row()]), properties)}
    assert cedb.updated_by_source(files) == expected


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
        ("Hacktivist", "Undetermined", ("", "none", "")),
        ("Nation-state", "ITA", ("IT", "assessed", f"Media and web sources, {SUFFIX}")),
    ],
)
def test_attribution_of_kept_rows(actor_type, iso3, expected):
    row = sheet_row(actor_type=actor_type, actor_country_iso3=iso3)
    kept = cedb.read_rows({cedb.WORKBOOK_NAME: workbook([row])}).kept
    assert tuple(kept.loc[0, ["actors", "attribution", "attributed_by"]]) == expected


@pytest.mark.parametrize("iso3", ["ZZZ", "", "RU"])
def test_unknown_actor_country_stops(iso3):
    rows = [sheet_row(actor_country_iso3=iso3, slug="BADSLUG000000001")]
    with pytest.raises(UserError, match="BADSLUG000000001"):
        slugs(rows)


def normalized(**changes: object) -> pd.DataFrame:
    row = sheet_row(**{"event_type": "Disruptive", "industry": "Energy", **changes})
    return cedb.normalize({cedb.WORKBOOK_NAME: workbook([row])})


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


def test_normalize_carries_the_attribution():
    row = only(actor_type="Nation-State", actor_country_iso3="RUS")
    assert (row["actors"], row["attribution"]) == ("RU", "assessed")
    assert str(row["attributed_by"]).endswith(SUFFIX)


@pytest.mark.parametrize(
    ("actor_type", "iso3", "attribution", "actor_name"),
    [
        ("Nation-State", "RUS", "assessed", "SVR (COZYBEAR)"),
        ("Hacktivist", "Undetermined", "none", None),
    ],
    ids=["raw value kept for the build", "no attribution, no name"],
)
def test_normalize_keeps_the_raw_actor_value_unless_there_is_no_attribution(
    actor_type, iso3, attribution, actor_name
):
    row = only(actor="SVR (COZYBEAR)", actor_type=actor_type, actor_country_iso3=iso3)
    assert row["attribution"] == attribution
    assert row["actor_name"] == actor_name


@pytest.mark.parametrize(
    ("event_type", "category"),
    [
        ("Disruptive", "service_disruption"),
        ("Mixed", "service_disruption"),
        ("Exploitive", "data_theft_or_leak"),
    ],
)
def test_category_from_event_type(event_type, category):
    assert only(event_type=event_type)["category"] == category


def test_undetermined_event_type_is_dropped():
    rows = [
        sheet_row(slug="a", event_type="Undetermined"),
        sheet_row(slug="b", event_type="Disruptive"),
    ]
    frame = cedb.normalize({cedb.WORKBOOK_NAME: workbook(rows)})
    assert list(frame["event_id"]) == ["cedb:b"]


@pytest.mark.parametrize("event_type", ["Wizard", "NA", "disruptive"])
def test_unknown_event_type_stops(event_type):
    with pytest.raises(UserError, match="BADSLUG000000001"):
        normalized(event_type=event_type, slug="BADSLUG000000001")


@pytest.mark.parametrize(
    ("cell", "url"),
    [
        ("https://a.example/x?y=1", "https://a.example/x?y=1"),
        ("http://a.example/x; https://b.example/y", "http://a.example/x"),
        ("https://a.example/x ; https://b.example/y", "https://a.example/x"),
        ("https://a.example/x, https://b.example/y", "https://a.example/x"),
        ("https://a.example/x,https://b.example/y", "https://a.example/x"),
        ("https://a.example/x (accessed in May)", "https://a.example/x"),
        ('Read <a href="https://a.example/x">here</a>', "https://a.example/x"),
        ("see 'https://a.example/x' now", "https://a.example/x"),
        ("NA", cedb.HOME_URL),
        ("ftp://a.example/x", cedb.HOME_URL),
        ("HTTPS://a.example/x", cedb.HOME_URL),
        ("", cedb.HOME_URL),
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
        ("NA", "A site was down", "Disruptive cyber event against Energy in Poland"),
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
        ("NA", "Disruptive cyber event in Poland"),
        ("", "Disruptive cyber event in Poland"),
    ],
)
def test_built_title_uses_event_type_industry_and_country(industry, title):
    frame = cedb.normalize(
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
        ("", r"cedb_title_actors\.csv.*header"),
        ("actor,x\nA,1\n", r"cedb_title_actors\.csv.*header"),
        ("actor\nA\n\nB\n", r"cedb_title_actors\.csv line 3"),
        ("actor\nA\n  \n", r"cedb_title_actors\.csv line 3"),
        ('actor\n""\n', r"cedb_title_actors\.csv line 2"),
        ("actor\nA,B\n", r"cedb_title_actors\.csv line 2"),
    ],
)
def test_broken_list_stops_and_names_file_and_line(tmp_path, text, message):
    with pytest.raises(UserError, match=message):
        cedb.read_title_actors(write_list(tmp_path, text))


@pytest.mark.parametrize(
    "changes",
    [
        {"actor_type": "Criminal"},
        {"country": "Japan", "country_iso3": "JPN"},
        {"event_date": datetime(2021, 12, 31)},
    ],
)
def test_attribution_check_skips_rows_that_are_not_kept(changes):
    assert slugs([sheet_row(actor_country_iso3="ZZZ", **changes)]) == []


PITFALL = "Ministry of Intelligence and Security (MOIS) (EUROPIUM / Homeland Justice)"


@pytest.mark.parametrize(
    ("raw", "names", "parts"),
    [
        ("Killnet", ["Killnet"], [["Killnet"]]),
        ("SVR (COZYBEAR)", ["SVR (COZYBEAR)"], [["SVR", "COZYBEAR"]]),
        ("NoName057(16)", ["NoName057(16)"], [["NoName057", "16"]]),
        ("Killnet,XakNet", ["Killnet,XakNet"], [["Killnet,XakNet"]]),
        ("SVR(COZYBEAR)", ["SVR(COZYBEAR)"], [["SVR", "COZYBEAR"]]),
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
        "no space, a group",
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
            "actor": ["APT29", "Killnet", "XakNet", "Alpha", "Beta"],
            "aliases": [["COZYBEAR"], [], [], ["Shared"], ["Shared"]],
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
        ("Shared", ""),
        ("Alpha (Shared)", "Alpha"),
        ("Alpha (Killnet)", ""),
        ("Unknown Crew (Li Xiaoyu)", ""),
        ("", ""),
    ],
)
def test_actor_value_resolves_to_one_group_per_name_or_to_nothing(raw, expected):
    assert cedb.canonical_names(raw, LOOKUP) == expected
