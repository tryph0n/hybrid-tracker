"""Fail when the app catalogue does not follow the code.

`app` re-extracts the template of the app catalogue (`src/tracker/locales`)
and fails when its messages differ from the committed template. It then reads
the catalogue of each language, and fails on a message with no translation, a
fuzzy message (a message whose English text changed: the page shows the
English text for it) and a message that the template no longer has. It also
fails on a French text that drops or renames a placeholder of its English
entry (in any plural form), on a French text whose brace marks (`{name}`, filled
by `str.format`) are not those of its English entry or whose braces do not pair
(`{{` and `}}` are not marks), on a lone `%` in a plural entry or in an entry
with a placeholder, on a plain space before `:` `;` `!` `?`, after `«` or
before `»`, and on a straight apostrophe U+0027 outside a code span in a French
text (U+2019 is the apostrophe of set text, Unicode 18.0, section 6.2.7; the
English `msgid` keeps U+0027), also in the French column of the glossary of
the maintainer guide (`docs/maintainer.md`; it fails too when the glossary
table has no row): `pybabel compile` lets these through, and the lone `%` and
the wrong brace marks fail only when the page shows the text. With
`--english-only`, `app` runs only the template check.

Usage (from the repository root):
    uv run python scripts/check_translations.py app [--english-only]

The `pybabel` commands that write or update the app catalogue are in the
maintainer guide, section "Update the app catalogue" (`docs/maintainer.md`).
"""

import re
import string
import sys
import tempfile
from pathlib import Path

from babel.messages import Message
from babel.messages.frontend import CommandLineInterface
from babel.messages.pofile import read_po

from tracker.display import i18n
from tracker.paths import ROOT

APP_LOCALES = i18n.LOCALES
APP_TEMPLATE = APP_LOCALES / f"{i18n.DOMAIN}.pot"
GUIDE = ROOT / "docs" / "maintainer.md"
GLOSSARY_HEADING = "### French glossary"

PLACEHOLDER = re.compile(r"%\((\w+)\)[-#0 +]*\d*(?:\.\d+)?[a-zA-Z]")
LONE_PERCENT = re.compile(r"%(?!%)")
PLAIN_SPACE_MARK = re.compile(r" [:;!?»]|« ")
CODE_SPAN = re.compile(r"`[^`]*`")
STRAIGHT_APOSTROPHE = "'"


def straight_apostrophes(text: str) -> list[int]:
    """The offsets of each U+0027 in a French text, outside its code spans.

    A code span (text between backticks) keeps U+0027, as code does. One right
    before or after a span is in the French text and is found.
    """
    spans = [match.span() for match in CODE_SPAN.finditer(text)]
    return [
        offset
        for offset, char in enumerate(text)
        if char == STRAIGHT_APOSTROPHE
        and not any(start <= offset < end for start, end in spans)
    ]


def brace_marks(text: str) -> set[str] | None:
    """The names of the `{name}` marks of a text, or None when its braces do not pair."""
    try:
        return {
            name for _, name, _, _ in string.Formatter().parse(text) if name is not None
        }
    except ValueError:
        return None


def shown_id(message_id: str | tuple[str, ...]) -> str:
    """A short form of a message ID for a report (the singular of a plural message)."""
    singular = message_id if isinstance(message_id, str) else message_id[0]
    return singular.replace("\n", " ")[:60]


def catalogue_messages(path: Path) -> dict[tuple[object, str | None], Message]:
    """The messages of a catalogue by (message ID, context), without the header."""
    with path.open("rb") as file:
        return {(m.id, m.context): m for m in read_po(file) if m.id}


def message_problems(domain: str, pot: Path, po: Path) -> list[str]:
    """The messages of a French catalogue that do not follow the English one."""
    english = catalogue_messages(pot)
    french = catalogue_messages(po)
    problems = []
    for key, message in english.items():
        found = french.get(key)
        shown = shown_id(message.id)
        forms = found.string if found is not None else ""
        if isinstance(forms, str):
            forms = (forms,)
        if found is None or not all(forms):
            problems.append(f"{domain}: no translation for {shown!r}.")
        elif found.fuzzy:
            problems.append(f"{domain}: fuzzy translation for {shown!r}.")
    for key, message in french.items():
        if key not in english:
            shown = shown_id(message.id)
            problems.append(f"{domain}: the template no longer has {shown!r}.")
    return problems


def forms_of(text: str | tuple[str, ...]) -> tuple[str, ...]:
    """The texts of a message: one for a singular message, one for each plural form."""
    return (text,) if isinstance(text, str) else tuple(text)


def text_problems(domain: str, english: Message, french: Message) -> list[str]:
    """What `pybabel compile` lets through in the French text of a message.

    The first French form (a count of 0 or 1) follows the singular English text
    and the other forms follow the plural English text.

    Returns:
        One text for each rule that a French form breaks, with the entry named.
    """
    english_forms = forms_of(english.id)
    plural_or_placeholder = len(english_forms) > 1 or any(
        PLACEHOLDER.search(form) for form in english_forms
    )
    shown = shown_id(english.id)
    problems = []
    for number, form in enumerate(forms_of(french.string)):
        if not form:
            continue
        model = english_forms[min(number, len(english_forms) - 1)]
        wanted, found = set(PLACEHOLDER.findall(model)), set(PLACEHOLDER.findall(form))
        if wanted != found:
            problems.append(
                f"{domain}: form {number} of {shown!r} has the placeholders "
                f"{sorted(found)}, the English text has {sorted(wanted)}."
            )
        wanted_marks = brace_marks(model) or set()
        found_marks = brace_marks(form)
        if found_marks is None:
            problems.append(
                f"{domain}: form {number} of {shown!r} has a brace that does not "
                "pair: write `{{` or `}}` for a literal brace."
            )
        elif wanted_marks != found_marks:
            problems.append(
                f"{domain}: form {number} of {shown!r} has the marks "
                f"{sorted(found_marks)}, the English text has {sorted(wanted_marks)}."
            )
        bare = PLACEHOLDER.sub("", form.replace("%%", ""))
        if plural_or_placeholder and LONE_PERCENT.search(bare):
            problems.append(
                f"{domain}: form {number} of {shown!r} has a lone `%`: write `%%`."
            )
        if PLAIN_SPACE_MARK.search(form):
            problems.append(
                f"{domain}: form {number} of {shown!r} has a plain space before "
                "`:` `;` `!` `?` `\u00bb` or after `\u00ab`: write U+00A0."
            )
    return problems


def shown_file(path: Path) -> str:
    """A file for a report: its path from the repository root when it is under it."""
    return (path.relative_to(ROOT) if path.is_relative_to(ROOT) else path).as_posix()


def apostrophe_problem(domain: str, path: Path, line: int, entry: str) -> str:
    """The report of a straight apostrophe: the file, the line and the text."""
    return (
        f"{domain}: {shown_file(path)} line {line} has a straight "
        f"apostrophe in the text of {entry!r}: write U+2019."
    )


def msgstr_forms(lines: list[str]) -> list[tuple[int, list[tuple[int, str]]]]:
    """The `msgstr` texts of a .po file, one for each plural form.

    Blank lines and comments do not end an entry, as in Babel. A text keeps its
    escapes: none of them stands for an apostrophe or a backtick.

    Returns:
        For each form, the line of its `msgid` (`Message.lineno`), and the
        (line number, text) of each line of its value.
    """
    forms: list[tuple[int, list[tuple[int, str]]]] = []
    msgid_line = 0
    pieces: list[tuple[int, str]] = []
    for number, line in enumerate(lines, 1):
        keyword, quote, text = line.strip().partition('"')
        if not quote or keyword.startswith("#"):
            continue
        keyword = keyword.strip()
        if keyword == "msgid":
            msgid_line = number
        if keyword:
            pieces = []
            if keyword.startswith("msgstr"):
                forms.append((msgid_line, pieces))
        pieces.append((number, text.removesuffix('"')))
    return forms


def apostrophe_problems(domain: str, po: Path) -> list[str]:
    """The lines of a French catalogue whose `msgstr` holds a straight apostrophe.

    The line named is the line of the apostrophe in the file, not the `msgid`
    line that Babel gives as `Message.lineno`.
    """
    entries = {m.lineno: shown_id(m.id) for m in catalogue_messages(po).values()}
    problems = []
    for msgid_line, pieces in msgstr_forms(po.read_text(encoding="utf-8").split("\n")):
        if msgid_line not in entries:
            continue
        text = "".join(part for _, part in pieces)
        owners = [number for number, part in pieces for _ in part]
        problems += [
            apostrophe_problem(domain, po, owners[offset], entries[msgid_line])
            for offset in straight_apostrophes(text)
        ]
    return problems


def glossary_rows(lines: list[str]) -> list[tuple[int, list[str]]]:
    """The (line number, cells) of each row of the French glossary table.

    The table is under `GLOSSARY_HEADING`, up to the next heading. Its header
    and its separator line are not rows.
    """
    start = next(
        (number for number, line in enumerate(lines) if line == GLOSSARY_HEADING), None
    )
    if start is None:
        return []
    rows = []
    for number, line in enumerate(lines[start + 1 :], start + 2):
        if line.startswith("#"):
            break
        if line.startswith("|"):
            rows.append((number, [cell.strip() for cell in line.strip("|").split("|")]))
    return rows[2:]


def glossary_problems(guide: Path) -> list[str]:
    """The lines of the glossary whose French cell holds a straight apostrophe.

    A guide with no glossary row, or a row with other than two cells, is a
    problem: the rule would read nothing and pass.
    """
    rows = glossary_rows(guide.read_text(encoding="utf-8").split("\n"))
    if not rows:
        return [f"guide: {shown_file(guide)} has no row under {GLOSSARY_HEADING!r}."]
    problems = []
    for number, cells in rows:
        if len(cells) != 2:
            problems.append(
                f"guide: {shown_file(guide)} line {number} has {len(cells)} cells, "
                "the glossary has 2."
            )
            continue
        problems += [
            apostrophe_problem("guide", guide, number, cells[1])
            for _ in straight_apostrophes(cells[1])
        ]
    return problems


def message_keys(pot: Path) -> set[tuple[object, str | None]]:
    """The (message, context) pairs of a template, with no header and no location."""
    return {
        (message.id, message.context)
        for message in read_po(pot.open("rb"))
        if message.id
    }


def template_problems(committed: Path, fresh: Path) -> list[str]:
    """The messages that a new extract adds to or drops from the committed template.

    The header is left out: a new extract writes the year, the Babel version and
    the creation date in it.
    """
    old, new = message_keys(committed), message_keys(fresh)
    added = [
        f"app: the template lacks {shown_id(key[0])!r}."
        for key in sorted(new - old, key=repr)
    ]
    dropped = [
        f"app: the template has {shown_id(key[0])!r}, which the code no longer has."
        for key in sorted(old - new, key=repr)
    ]
    return added + dropped


def extract_template(target: Path) -> None:
    """Extract the messages of `src` with the command of the maintainer guide."""
    CommandLineInterface().run(
        [
            "pybabel",
            "-q",
            "extract",
            "-F",
            str(ROOT / "babel.cfg"),
            "-k",
            "lazy_gettext",
            "-k",
            "translatable",
        ]
        + ["--project=hybrid-tracker", "-o", str(target), str(ROOT / "src")]
    )


def app_problems(
    locales: Path, template: Path, english_only: bool = False, guide: Path = GUIDE
) -> list[str]:
    """The template check, then the checks of each catalogue and of the glossary.

    The catalogue checks are the missing and fuzzy entries, the entries that the
    template no longer has and the French text rules. With `english_only`, only
    the template check runs.
    """
    with tempfile.TemporaryDirectory() as folder:
        fresh = Path(folder) / f"{i18n.DOMAIN}.pot"
        extract_template(fresh)
        problems = template_problems(template, fresh)
    if english_only:
        return problems
    for po in sorted(locales.glob(f"*/LC_MESSAGES/{i18n.DOMAIN}.po")):
        domain = f"app/{po.parts[-3]}"
        problems += message_problems(domain, template, po)
        english = catalogue_messages(template)
        for key, message in catalogue_messages(po).items():
            if key in english:
                problems += text_problems(domain, english[key], message)
        problems += apostrophe_problems(domain, po)
    return problems + glossary_problems(guide)


def report(problems: list[str], ok: str) -> int:
    """Print the problems, or the ok line, and give the exit status."""
    for problem in problems:
        print(problem)
    if not problems:
        print(ok)
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    """Run the check that the first argument names and give the exit status."""
    command = argv[1] if len(argv) > 1 else ""
    if command == "app":
        english_only = "--english-only" in argv[2:]
        return report(
            app_problems(APP_LOCALES, APP_TEMPLATE, english_only),
            "The app template follows the code."
            if english_only
            else "The app template and catalogues follow the code.",
        )
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
