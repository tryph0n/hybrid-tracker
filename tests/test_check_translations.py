"""Tests of scripts/check_translations.py, the app catalogue check."""

import importlib.util

import pytest
from babel.messages import Message
from conftest import ROOT

spec = importlib.util.spec_from_file_location(
    "check_translations", ROOT / "scripts" / "check_translations.py"
)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

HEADER = 'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'


def catalogue(*entries):
    """The text of a .pot or .po file from (flags, msgid, msgstr) entries."""
    return HEADER + "".join(
        f'{flags}msgid "{msgid}"\nmsgstr "{msgstr}"\n\n'
        for flags, msgid, msgstr in entries
    )


def test_message_problems_name_each_failure_case(tmp_path):
    pot = tmp_path / "d.pot"
    po = tmp_path / "d.po"
    pot.write_text(
        catalogue(
            ("", "same", ""), ("", "empty", ""), ("", "fuzzy", ""), ("", "new text", "")
        )
    )
    po.write_text(
        catalogue(
            ("", "same", "pareil"),
            ("", "empty", ""),
            ("#, fuzzy\n", "fuzzy", "flou"),
            ("", "old text", "ancien"),
        )
    )
    assert check.message_problems("d", pot, po) == [
        "d: no translation for 'empty'.",
        "d: fuzzy translation for 'fuzzy'.",
        "d: no translation for 'new text'.",
        "d: the template no longer has 'old text'.",
    ]


PLURAL_HEADER = (
    'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
    '"Plural-Forms: nplurals=2; plural=(n > 1);\\n"\n\n'
)


def plural_catalogue(*forms):
    """A catalogue with one plural entry whose msgstr forms are given."""
    entry = 'msgid "%(count)d event"\nmsgid_plural "%(count)d events"\n'
    return (
        PLURAL_HEADER
        + entry
        + "".join(f'msgstr[{index}] "{form}"\n' for index, form in enumerate(forms))
    )


@pytest.mark.parametrize(
    ("forms", "expected"),
    [
        (("evenement", "evenements"), []),
        (("evenement", ""), ["d: no translation for '%(count)d event'."]),
    ],
    ids=["all forms filled", "one form empty"],
)
def test_message_problems_fail_on_a_plural_entry_with_an_empty_form(
    tmp_path, forms, expected
):
    pot = tmp_path / "d.pot"
    po = tmp_path / "d.po"
    pot.write_text(plural_catalogue("", ""))
    po.write_text(plural_catalogue(*forms))
    assert check.message_problems("d", pot, po) == expected


def test_template_check_ignores_the_header_and_the_locations(tmp_path):
    committed = tmp_path / "committed.pot"
    fresh = tmp_path / "fresh.pot"
    committed.write_text(
        "# Copyright (C) 2026\n"
        'msgid ""\nmsgstr ""\n"Generated-By: Babel 2.19.0\\n"\n'
        '"POT-Creation-Date: 2026-12-10 17:10+0100\\n"\n\n'
        '#: src/a.py\nmsgid "same"\nmsgstr ""\n'
    )
    fresh.write_text(
        "# Copyright (C) 2027\n"
        'msgid ""\nmsgstr ""\n"Generated-By: Babel 2.20.0\\n"\n'
        '"POT-Creation-Date: 2027-01-01 00:05+0000\\n"\n\n'
        '#: src/a.py:42\nmsgid "same"\nmsgstr ""\n'
    )
    assert check.template_problems(committed, fresh) == []


def test_template_check_names_a_new_and_a_dropped_message(tmp_path):
    committed = tmp_path / "committed.pot"
    fresh = tmp_path / "fresh.pot"
    committed.write_text(catalogue(("", "same", ""), ("", "dropped", "")))
    fresh.write_text(catalogue(("", "same", ""), ("", "new", "")))
    assert check.template_problems(committed, fresh) == [
        "app: the template lacks 'new'.",
        "app: the template has 'dropped', which the code no longer has.",
    ]


def test_app_check_passes_on_the_branch_with_no_catalogue(tmp_path):
    template = ROOT / "src" / "tracker" / "locales" / "messages.pot"
    assert check.app_problems(tmp_path, template) == []


def test_app_check_reads_the_catalogue_of_each_language(tmp_path, monkeypatch):
    template = tmp_path / "messages.pot"
    template.write_text(catalogue(("", "text", "")))
    monkeypatch.setattr(
        check,
        "extract_template",
        lambda target: target.write_text(template.read_text()),
    )
    fr = tmp_path / "fr" / "LC_MESSAGES"
    fr.mkdir(parents=True)
    (fr / "messages.po").write_text(catalogue(("", "text", "")))
    assert check.app_problems(tmp_path, template) == [
        "app/fr: no translation for 'text'."
    ]


def test_english_only_skips_the_catalogues_but_not_the_template(tmp_path, monkeypatch):
    template = tmp_path / "messages.pot"
    template.write_text(catalogue(("", "text", "")))
    fresh = {"text": template.read_text()}
    monkeypatch.setattr(
        check, "extract_template", lambda target: target.write_text(fresh["text"])
    )
    fr = tmp_path / "fr" / "LC_MESSAGES"
    fr.mkdir(parents=True)
    (fr / "messages.po").write_text(catalogue(("", "text", "")))
    monkeypatch.setattr(check, "APP_LOCALES", tmp_path)
    monkeypatch.setattr(check, "APP_TEMPLATE", template)
    app = ["check_translations.py", "app"]

    assert check.main(app) == 1
    assert check.main([*app, "--english-only"]) == 0

    fresh["text"] = catalogue(("", "other", ""))
    assert check.main(app) == 1
    assert check.main([*app, "--english-only"]) == 1


def test_message_problems_match_the_plural_form_and_the_context(tmp_path):
    pot = tmp_path / "d.pot"
    po = tmp_path / "d.po"
    pot.write_text(
        plural_catalogue("", "") + '\nmsgctxt "menu"\nmsgid "Open"\nmsgstr ""\n'
    )
    po.write_text(
        PLURAL_HEADER
        + 'msgid "%(count)d event"\nmsgstr "evenement"\n\n'
        + 'msgid "Open"\nmsgstr "Ouvert"\n'
    )
    assert check.message_problems("d", pot, po) == [
        "d: no translation for '%(count)d event'.",
        "d: no translation for 'Open'.",
        "d: the template no longer has '%(count)d event'.",
        "d: the template no longer has 'Open'.",
    ]


NBSP = "\u00a0"
PLURAL = ("%(number)s incident: %(state)s", "%(number)s incidents: %(state)s")


@pytest.mark.parametrize(
    ("english", "french", "expected"),
    [
        ("Hello", "Bonjour", []),
        ("%(name)s: 5%%", f"%(name)s{NBSP}: 5%%", []),
        (PLURAL, (f"%(number)s incident{NBSP}: %(state)s",) * 3, []),
        ("%(name)s here", "ici", ["placeholders []"]),
        ("%(name)s here", "%(nom)s ici", ["placeholders ['nom']"]),
        (PLURAL, ("%(number)s a %(state)s",) * 2 + ("%(state)s c",), ["form 2"]),
        (("One event", "%(count)d events"), ("Un", "%(count)d x", "%(count)d y"), []),
        (PLURAL, ("%(number)s a %(state)s",) * 2 + ("%(number)s a",), ["form 2"]),
        (PLURAL, ("%(number)s a %(state)s 5%",) * 3, ["lone `%`"] * 3),
        ("%(n)s a", "%(n)s 5%", ["lone `%`"]),
        ("%(n)s a", "%(n)s 5%%", []),
        ("Rate 5%", "Taux 5%", []),
        ("Rate", "Taux :", ["plain space"]),
        ("Rate", "Taux ;", ["plain space"]),
        ("Rate", "Quoi !", ["plain space"]),
        ("Rate", "Quoi ?", ["plain space"]),
        ("Rate", "« mot »", ["plain space"]),
        ("Rate", f"«{NBSP}mot{NBSP}»", []),
        ("Rate", f"a{NBSP}: b: c", []),
        ("Rate", "a, b. c", []),
        ("Hi {name}", "Salut", ["marks []"]),
        ("Hi {name}", "Salut {nom}", ["marks ['nom']"]),
        ("Hi {name}", "Salut {name} {extra}", ["marks ['extra', 'name']"]),
        ("{a} and {b}", "{b} et {a}", []),
        ("{a} and {b}", "{a} et {a}", ["marks ['a']"]),
        ("Hi {{name}}", "Salut {{name}}", []),
        ("Hi", "Salut {", ["does not pair"]),
        ("Hi {name}", "Salut }{name}", ["does not pair"]),
        ("Hi {", "Salut", []),
        (("One {n}", "{n} many"), ("Un {n}", "{n} x", "{m} y"), ["form 2"]),
    ],
    ids=[
        "plain",
        "percent and nbsp",
        "plural ok in three forms",
        "dropped placeholder",
        "renamed placeholder",
        "wrong placeholder in the third form",
        "singular with no placeholder",
        "dropped in the third form",
        "lone percent in each plural form",
        "lone percent beside a placeholder",
        "doubled percent",
        "lone percent in a plain entry",
        "space before colon",
        "space before semicolon",
        "space before exclamation",
        "space before question",
        "space inside guillemets",
        "nbsp inside guillemets",
        "nbsp before colon, none after",
        "no mark",
        "dropped brace mark",
        "renamed brace mark",
        "added brace mark",
        "brace marks in another order",
        "brace mark dropped for a repeated one",
        "doubled braces are no mark",
        "lone open brace in French",
        "lone close brace in French",
        "English text that does not parse",
        "wrong brace mark in the third form",
    ],
)
def test_text_problems_name_each_rule_that_a_french_text_breaks(
    english, french, expected
):
    problems = check.text_problems("d", Message(english), Message(english, french))

    assert len(problems) == len(expected)
    for problem, part in zip(problems, expected, strict=True):
        assert problem.startswith("d: form ") and part in problem
        assert repr(check.shown_id(english)) in problem


def test_the_app_check_reports_the_text_rules_of_a_catalogue_with_the_entry_named(
    tmp_path, monkeypatch
):
    template = tmp_path / "messages.pot"
    template.write_text(catalogue(("", "%(n)s left", ""), ("", "Done", "")))
    monkeypatch.setattr(
        check,
        "extract_template",
        lambda target: target.write_text(template.read_text()),
    )
    fr = tmp_path / "fr" / "LC_MESSAGES"
    fr.mkdir(parents=True)
    (fr / "messages.po").write_text(
        catalogue(("", "%(n)s left", "reste 5%"), ("", "Done", "Fini !"))
    )

    assert check.app_problems(tmp_path, template) == [
        (
            "app/fr: form 0 of '%(n)s left' has the placeholders [], the English "
            "text has ['n']."
        ),
        "app/fr: form 0 of '%(n)s left' has a lone `%`: write `%%`.",
        (
            "app/fr: form 0 of 'Done' has a plain space before `:` `;` `!` `?` "
            "`\u00bb` or after `\u00ab`: write U+00A0."
        ),
    ]
