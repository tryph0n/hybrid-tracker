"""The script that makes the basemap style files, and the files and table that it wrote."""

import hashlib
import importlib.util
import json

import pytest
from conftest import ROOT

from tracker.display.basemap_files import THEMES, read_files
from tracker.display.i18n import LANGUAGES
from tracker.paths import STATIC_DIR

spec = importlib.util.spec_from_file_location(
    "make_basemap_styles", ROOT / "scripts" / "make_basemap_styles.py"
)
make = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make)

FILES = read_files()


def style_file(theme, language):
    return json.loads((STATIC_DIR / FILES[theme][language]).read_text())


def text_fields(style):
    return [
        layer["layout"]["text-field"]
        for layer in style["layers"]
        if "text-field" in layer.get("layout", {})
    ]


def small_style(*layers):
    return {
        "version": 8,
        "sources": {"openmaptiles": {}, "ne2_shaded": {}},
        "layers": list(layers),
    }


def label(layer_id, text_field, **layout):
    return {
        "id": layer_id,
        "source": "openmaptiles",
        "layout": {"text-field": text_field, **layout},
    }


NAME = ["get", "name"]
REF = ["to-string", ["get", "ref"]]


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_the_table_names_an_existing_style_file_for_each_theme_and_language(
    theme, language
):
    assert (STATIC_DIR / FILES[theme][language]).is_file()


def test_the_folder_holds_no_style_file_that_the_table_does_not_name():
    named = {name for theme in FILES.values() for name in theme.values()}

    assert {p.name for p in STATIC_DIR.glob("basemap-*")} == named
    assert set(FILES) == set(THEMES)


def test_the_name_of_each_style_file_is_the_hash_of_its_content():
    for theme in FILES.values():
        for name in theme.values():
            content = (STATIC_DIR / name).read_bytes()
            assert name.endswith(f"-{hashlib.sha256(content).hexdigest()[:12]}.json")
            assert content.endswith(b"\n")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_each_name_label_reads_the_language_then_latin_then_local_and_road_numbers_read_ref(
    theme, language
):
    fields = text_fields(style_file(theme, language))
    expected = [
        "coalesce",
        ["get", f"name:{language}"],
        ["get", "name:latin"],
        ["get", "name"],
    ]

    assert fields.count(expected) >= 12
    assert fields.count(REF) >= 1
    assert all(field in (expected, REF) for field in fields)


@pytest.mark.parametrize("theme", THEMES)
def test_no_layer_asks_for_the_icon_circle_11_and_the_unused_source_is_gone(theme):
    style = style_file(theme, "en")

    assert "circle-11" not in json.dumps(
        [layer.get("layout") for layer in style["layers"]]
    )
    assert "ne2_shaded" not in style["sources"]


def test_localize_changes_name_labels_only_and_drops_the_bad_icon_and_the_unused_source():
    source = small_style(
        label("place", ["get", "name_en"], **{"icon-image": ["step", 1, "circle-11"]}),
        label("shield", REF, **{"icon-image": "road_2"}),
    )

    result = make.localize(source, "fr", "test")

    place, shield = result["layers"]
    assert place["layout"] == {
        "text-field": ["coalesce", ["get", "name:fr"], ["get", "name:latin"], NAME]
    }
    assert shield["layout"] == {"text-field": REF, "icon-image": "road_2"}
    assert "ne2_shaded" not in result["sources"]
    assert "ne2_shaded" in source["sources"]


@pytest.mark.parametrize(
    ("layers", "message"),
    [
        pytest.param([label("roads", REF)], "no name label", id="no-name-label"),
        pytest.param(
            [label("a", NAME), label("b", ["literal", "x"])],
            "neither a name nor ref",
            id="unknown-text-field",
        ),
        pytest.param(
            [label("a", NAME), {"id": "hill", "source": "ne2_shaded"}],
            "reads ne2_shaded",
            id="layer-reads-the-removed-source",
        ),
    ],
)
def test_localize_stops_on_a_style_it_cannot_change_safely(layers, message):
    with pytest.raises(ValueError, match=message):
        make.localize(small_style(*layers), "en", "test")


def snapshot(folder):
    return {
        p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def test_a_download_that_fails_changes_no_file(tmp_path, monkeypatch):
    (tmp_path / "NOTICE.txt").write_text("old\n")
    table = tmp_path / "table.json"
    table.write_text("old")
    before = snapshot(tmp_path)
    monkeypatch.setattr(make, "STATIC_DIR", tmp_path)
    monkeypatch.setattr(make, "TABLE_PATH", table)

    def fail(url):
        raise OSError("down")

    monkeypatch.setattr(make.http, "get_json", fail)

    with pytest.raises(OSError, match="down"):
        make.main()

    assert snapshot(tmp_path) == before


def test_a_style_with_no_name_label_changes_no_file(tmp_path):
    styles = {
        "light": small_style(label("a", NAME)),
        "dark": small_style(label("roads", REF)),
    }
    (tmp_path / "NOTICE.txt").write_text("old\n")
    before = snapshot(tmp_path)

    with pytest.raises(ValueError, match="no name label"):
        make.write_files(styles, {}, tmp_path, tmp_path / "table.json", "2026-01-01")

    assert snapshot(tmp_path) == before


def test_write_files_replaces_its_old_files_and_its_notice_entry_and_keeps_the_others(
    tmp_path,
):
    other = "fonts/A.woff2: a font, unchanged.\nVersion: 1\n"
    (tmp_path / "NOTICE.txt").write_text(other)
    (tmp_path / "basemap-light-en-000000000000.json").write_text("old")
    styles = {theme: small_style(label("a", NAME)) for theme in THEMES}
    licences = {"bright.txt": b"licence \n"}

    for copied in ("2026-01-01", "2026-02-02"):
        table = make.write_files(
            styles, licences, tmp_path, tmp_path / "table.json", copied
        )

    names = sorted(p.name for p in tmp_path.glob("basemap-*"))
    assert names == sorted(n for theme in table.values() for n in theme.values())
    assert (tmp_path / "licences" / "bright.txt").read_bytes() == b"licence \n"
    notice = (tmp_path / "NOTICE.txt").read_text()
    assert notice.endswith("\n\n" + other)
    assert "Copied: 2026-02-02" in notice and "2026-01-01" not in notice
    assert notice.count("basemap-") == len(names)
    assert json.loads((tmp_path / "table.json").read_text()) == {"files": table}


def test_the_notice_names_the_style_files_and_keeps_the_other_entries_and_the_licence_copies_exist():
    notice = (STATIC_DIR / "NOTICE.txt").read_text()

    for theme in FILES.values():
        for name in theme.values():
            assert name in notice
    for text in (
        "openfreemap.org/styles",
        "Copied: ",
        "Change: ",
        "BSD 3-Clause",
        "CC BY 4.0",
        "MIT",
    ):
        assert text in notice
    assert "countries-" in notice and "fonts/AtkinsonHyperlegibleNext" in notice
    for licence in ("bright.txt", "dark.txt", "openfreemap-changes.txt"):
        assert "Copyright" in (STATIC_DIR / "licences" / licence).read_text()
