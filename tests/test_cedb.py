"""The CEDB adapter on a written sample of the workbook and a recorded page."""

import io
import zipfile
from datetime import datetime

import openpyxl
import pytest
from conftest import FIXTURES

from tracker import cedb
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
