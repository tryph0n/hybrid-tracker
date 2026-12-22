"""Tests of scripts/make_formats.py and of the language files that it writes."""

import ast
import importlib.util
import json

import pycountry
import pytest
from conftest import ROOT

from app.language import LANGUAGES
from tracker.countries import UNREGISTERED_CODES, country_name

spec = importlib.util.spec_from_file_location(
    "make_formats", ROOT / "scripts" / "make_formats.py"
)
formats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formats)


def committed(language):
    return json.loads(formats.path_of(language).read_text())


def test_the_committed_files_equal_what_the_locked_babel_writes():
    assert formats.stale() == []


def test_check_fails_on_a_changed_file_and_on_a_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(formats, "path_of", lambda code: tmp_path / f"{code}.json")
    assert formats.main(["check"]) == 1
    assert formats.main(["write"]) == 0
    assert formats.main(["check"]) == 0
    (tmp_path / "fr.json").write_text("{}\n")
    assert formats.stale() == ["fr"]


@pytest.mark.parametrize("language", list(LANGUAGES))
def test_each_language_of_the_switch_has_a_file(language):
    assert committed(language)["language"] == language


def test_the_french_file_names_each_code_that_country_name_names():
    codes = {c.alpha_2 for c in pycountry.countries} | set(UNREGISTERED_CODES)
    names = committed("fr")["countries"]
    assert codes <= set(names)
    assert all(names[c] for c in codes)
    assert names["CZ"] == "Tchéquie"
    assert country_name("CZ") == "Czechia"


def test_the_english_file_has_no_country_names():
    assert "countries" not in committed("en")


def test_the_files_hold_the_marks_and_the_lists_from_sunday():
    en, fr = committed("en"), committed("fr")
    assert (en["decimal"], en["group"], en["percent_pattern"]) == (".", ",", "#,##0%")
    assert fr["decimal"] == ","
    assert fr["group"] == "\u202f"
    assert fr["percent_pattern"] == "#,##0\u00a0%"
    assert en["days"]["order"] == fr["days"]["order"] == "sunday first"
    assert en["days"]["wide"][0] == "Sunday"
    assert fr["days"]["wide"][:2] == ["dimanche", "lundi"]
    assert fr["days"]["abbreviated"][0] == "dim."
    assert fr["months"]["wide"][2] == "mars"
    assert en["months"]["abbreviated"][8] == "Sep"
    assert len(fr["months"]["wide"]) == len(fr["months"]["abbreviated"]) == 12


def test_no_module_of_src_imports_babel():
    importing = []
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            if any(n.split(".")[0] == "babel" for n in names):
                importing.append(str(path))
    assert importing == []
