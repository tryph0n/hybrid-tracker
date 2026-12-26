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


GLOSSARY_HEAD = "### French glossary\n\nIntro.\n\n| English | French |\n|---|---|\n"


def clean_guide(tmp_path):
    """A guide whose glossary has one row with no straight apostrophe."""
    guide = tmp_path / "maintainer.md"
    guide.write_text(GLOSSARY_HEAD + "| a | a |\n")
    return guide


def test_app_check_passes_on_the_branch_with_no_catalogue(tmp_path):
    template = ROOT / "src" / "tracker" / "locales" / "messages.pot"
    assert check.app_problems(tmp_path, template, clean_guide(tmp_path)) == []


def write_catalogues(tmp_path, monkeypatch, template_text, french_text):
    """Write a template and a French catalogue, and point the app check at them."""
    template = tmp_path / "messages.pot"
    template.write_text(template_text)
    monkeypatch.setattr(
        check,
        "extract_template",
        lambda target: target.write_text(template.read_text()),
    )
    fr = tmp_path / "fr" / "LC_MESSAGES"
    fr.mkdir(parents=True)
    (fr / "messages.po").write_text(french_text)
    monkeypatch.setattr(check, "APP_LOCALES", tmp_path)
    monkeypatch.setattr(check, "APP_TEMPLATE", template)
    monkeypatch.setattr(check, "GUIDE", clean_guide(tmp_path))
    return template


def test_app_check_reads_the_catalogue_of_each_language(tmp_path, monkeypatch):
    text = catalogue(("", "text", ""))
    template = write_catalogues(tmp_path, monkeypatch, text, text)

    assert check.app_problems(tmp_path, template, clean_guide(tmp_path)) == [
        "app/fr: no translation for 'text'."
    ]


def test_english_only_skips_the_catalogues_but_not_the_template(tmp_path, monkeypatch):
    text = catalogue(("", "text", ""))
    write_catalogues(tmp_path, monkeypatch, text, text)
    app = ["check_translations.py", "app"]

    assert check.main(app) == 1
    assert check.main([*app, "--english-only"]) == 0

    other = catalogue(("", "other", ""))
    monkeypatch.setattr(
        check, "extract_template", lambda target: target.write_text(other)
    )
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
    template = write_catalogues(
        tmp_path,
        monkeypatch,
        catalogue(("", "%(n)s left", ""), ("", "Done", "")),
        catalogue(("", "%(n)s left", "reste 5%"), ("", "Done", "Fini !")),
    )

    assert check.app_problems(tmp_path, template, clean_guide(tmp_path)) == [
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


@pytest.mark.parametrize(
    ("text", "offsets"),
    [
        ("l\u2019État", []),
        ("qu'`Undetermined` et d'autres", [2, 22]),
        ("le `l'État` de code", []),
        ("un `span sans fin et l'État", [22]),
        ("`a`'`b`", [3]),
    ],
    ids=[
        "typographic",
        "right before a code span",
        "inside a code span",
        "unpaired backtick is no span",
        "between two spans",
    ],
)
def test_straight_apostrophes_ignore_only_the_code_spans(text, offsets):
    assert check.straight_apostrophes(text) == offsets


APOSTROPHE_TEMPLATE = (
    'msgid "The source\'s analysts judge."\nmsgstr ""\n\n'
    'msgid "%(n)s event"\nmsgid_plural "%(n)s events"\nmsgstr[0] ""\n'
    'msgstr[1] ""\n\n'
    'msgid "Plain"\nmsgstr ""\n\n'
    'msgid "Code"\nmsgstr ""\n\n'
)
APOSTROPHE_CATALOGUE = (
    'msgid "The source\'s analysts judge."\n'
    'msgstr ""\n"Les analystes de la source jugent "\n"l\'État responsable."\n\n'
    'msgid "%(n)s event"\nmsgid_plural "%(n)s events"\n'
    'msgstr[0] "%(n)s incident"\nmsgstr[1] "%(n)s d\'incidents"\n\n'
    'msgid "Plain"\nmsgstr "Ce qu\u2019il faut"\n\n'
    'msgid "Code"\nmsgstr "Plus qu\'`Undetermined` et `l\'État`"\n\n'
)


def write_apostrophe_catalogue(tmp_path, monkeypatch):
    """A French catalogue with four entries, and the template that it follows."""
    return write_catalogues(
        tmp_path,
        monkeypatch,
        PLURAL_HEADER + APOSTROPHE_TEMPLATE,
        PLURAL_HEADER + APOSTROPHE_CATALOGUE,
    )


def test_the_app_check_names_the_line_of_each_straight_apostrophe(
    tmp_path, monkeypatch
):
    template = write_apostrophe_catalogue(tmp_path, monkeypatch)
    po = tmp_path / "fr" / "LC_MESSAGES" / "messages.po"
    lines = po.read_text().split("\n")
    wrapped = lines.index('"l\'État responsable."') + 1
    plural = lines.index('msgstr[1] "%(n)s d\'incidents"') + 1
    code = lines.index("msgstr \"Plus qu'`Undetermined` et `l'État`\"") + 1

    problems = check.app_problems(tmp_path, template, clean_guide(tmp_path))

    named = [p.split(" has ")[0] for p in problems]
    assert named == [
        f"app/fr: {po.as_posix()} line {line}" for line in (wrapped, plural, code)
    ]
    assert repr("The source's analysts judge.") in problems[0]
    assert "'%(n)s event'" in problems[1]
    assert "'Code'" in problems[2]


@pytest.mark.parametrize(
    ("entries", "lines"),
    [
        ('msgid "a"\nmsgstr "l\'a"\nmsgid "b"\nmsgstr "l\'b"\n', [2, 4]),
        ('msgid "a"\nmsgid_plural "b"\nmsgstr[0] "a"\n\nmsgstr[1] "l\'b"\n', [5]),
        ('msgid "a"\nmsgstr "l\'a"\n#~ msgid "b"\n#~ msgstr "l\'b"\n', [2]),
    ],
    ids=[
        "no blank line between two entries",
        "blank line before a plural form",
        "obsolete entry right after an entry",
    ],
)
def test_the_apostrophe_rule_reads_the_layouts_that_babel_reads(
    tmp_path, entries, lines
):
    po = tmp_path / "d.po"
    po.write_text(entries)

    problems = check.apostrophe_problems("d", po)

    assert [p.split(" has ")[0] for p in problems] == [
        f"d: {po.as_posix()} line {line}" for line in lines
    ]


def test_english_only_leaves_the_straight_apostrophes_out(tmp_path, monkeypatch):
    write_apostrophe_catalogue(tmp_path, monkeypatch)
    app = ["check_translations.py", "app"]

    assert check.main(app) == 1
    assert check.main([*app, "--english-only"]) == 0


@pytest.mark.parametrize(
    ("rows", "lines"),
    [
        ("| a | l'a |\n| b | b |\n| c | d'c |\n", [7, 9]),
        ("| a | a |\n b | l'b\n", [8]),
        ("| it's | l\u2019a |\n", []),
        ("| a | l'a et d'a |\n", [7]),
        ("| a | a |\n\n### Next\n\n| a | l'a |\n", []),
    ],
    ids=[
        "straight apostrophe in the French column",
        "indented row with no outer pipe",
        "straight apostrophe in the English column only",
        "two apostrophes in one row",
        "table after the next heading",
    ],
)
def test_the_glossary_rule_names_each_row_with_a_straight_apostrophe(
    tmp_path, rows, lines
):
    path = tmp_path / "maintainer.md"
    path.write_text(GLOSSARY_HEAD + rows)

    problems = check.glossary_problems(path)

    assert [p.split(" has ")[0] for p in problems] == [
        f"guide: {path.as_posix()} line {line}" for line in lines
    ]


@pytest.mark.parametrize(
    ("guide", "expected"),
    [
        (
            GLOSSARY_HEAD.replace("French glossary", "Glossary") + "| a | a |\n",
            "no row",
        ),
        (GLOSSARY_HEAD, "no row"),
        (GLOSSARY_HEAD + "| a | b | c |\n", "3 cells"),
    ],
    ids=["heading renamed", "table with no row", "row with three cells"],
)
def test_the_glossary_rule_fails_on_a_glossary_that_it_cannot_read(
    tmp_path, guide, expected
):
    path = tmp_path / "maintainer.md"
    path.write_text(guide)

    problems = check.glossary_problems(path)

    assert len(problems) == 1 and expected in problems[0]


def test_english_only_leaves_the_glossary_out(tmp_path):
    guide = tmp_path / "maintainer.md"
    guide.write_text(GLOSSARY_HEAD + "| a | l'a |\n")
    template = ROOT / "src" / "tracker" / "locales" / "messages.pot"

    assert check.app_problems(tmp_path, template, guide, english_only=True) == []
    assert len(check.app_problems(tmp_path, template, guide)) == 1
