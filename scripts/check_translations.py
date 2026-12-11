"""Fail when a French version of a docs page does not follow its English page.

A page has a French version when `docs/locale/fr/LC_MESSAGES/<domain>.po`
exists (the domain of a page is its top-level folder, or its own name at the
top level, as Sphinx names it with `gettext_compact`), or when its source has
a French diagram block. The checks find these pages by themselves and take no
list of files.

`sync` compares the message catalogue that `sphinx-build -b gettext` extracted
from the English pages with the French catalogue. It fails on a message with
no translation, a fuzzy message (a message whose English text changed: the
build shows the English text for it) and a French message that the English
pages no longer have. It also fails when the hash that a French diagram block
records is not the hash of its English block.

`app` re-extracts the template of the app catalogue (`src/tracker/locales`),
fails when its messages differ from the committed template, and applies the
`sync` rules on messages to each app catalogue.

`structure` compares the built English and French HTML of each translated
page, and fails when the headings (levels, count and order), the diagram node
IDs or the link targets differ.

A French diagram is written in the English source, next to the English one,
in `only` blocks that the tags `lang_en` and `lang_fr` select. Its first line
is a comment with the hash of the English diagram:

    ````{only} lang_en
    ```mermaid
    flowchart LR
      a["Sources"] --> b["Pipeline"]
    ```
    ````

    ````{only} lang_fr
    % translates: <hash printed by `diagram-hash`>
    ```mermaid
    flowchart LR
      a["Sources"] --> b["Pipeline"]
    ```
    ````

Usage (from the repository root, with `uv sync --group docs`):
    uv run sphinx-build -W --keep-going -b gettext docs docs/_build/gettext
    uv run python scripts/check_translations.py sync
    uv run sphinx-build -W --keep-going -b html -D language=fr docs docs/_build/html-fr
    uv run python scripts/check_translations.py structure
    uv run python scripts/check_translations.py diagram-hash <diagram file>
    uv run python scripts/check_translations.py app

To write or update the French catalogue of a domain:
    uv run pybabel init -i docs/_build/gettext/<domain>.pot -d docs/locale -l fr -D <domain>
    uv run pybabel update -i docs/_build/gettext/<domain>.pot -d docs/locale -l fr -D <domain>
"""

import hashlib
import re
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

from babel.messages.frontend import CommandLineInterface
from babel.messages.pofile import read_po

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
LANGUAGE = "fr"
LOCALE = DOCS / "locale" / LANGUAGE / "LC_MESSAGES"
POT = DOCS / "_build" / "gettext"
ENGLISH_HTML = DOCS / "_build" / "html"
FRENCH_HTML = DOCS / "_build" / f"html-{LANGUAGE}"
APP_LOCALES = ROOT / "src" / "tracker" / "locales"
APP_TEMPLATE = APP_LOCALES / "messages.pot"

ONLY = re.compile(
    r"^(?P<fence>`{4,})\{only\} lang_(?P<lang>en|fr)\n(?P<body>.*?)^(?P=fence)$",
    re.MULTILINE | re.DOTALL,
)
STAMP = re.compile(r"^% translates: (\S+)\n", re.MULTILINE)
MERMAID_KEYWORDS = {
    "flowchart",
    "graph",
    "subgraph",
    "end",
    "direction",
    "TB",
    "TD",
    "BT",
    "RL",
    "LR",
    "style",
    "classDef",
    "class",
    "linkStyle",
    "click",
}


def domain_of(docname: str) -> str:
    """The catalogue that holds the messages of a page, as `gettext_compact` names it."""
    return docname.split("/", 1)[0]


def sources(docs: Path) -> dict[str, Path]:
    """The Markdown pages of a docs folder, by document name."""
    return {
        page.relative_to(docs).with_suffix("").as_posix(): page
        for page in sorted(docs.rglob("*.md"))
        if "_build" not in page.relative_to(docs).parts
    }


def diagram_hash(diagram: str) -> str:
    """A short hash of a diagram text that ignores the layout of the lines."""
    normal = "\n".join(line.strip() for line in diagram.strip().splitlines())
    return hashlib.sha256(normal.encode("utf-8")).hexdigest()[:12]


def only_blocks(text: str) -> dict[str, list[str]]:
    """The bodies of the `only lang_en` and `only lang_fr` blocks of a page, in order."""
    blocks: dict[str, list[str]] = {"en": [], "fr": []}
    for match in ONLY.finditer(text):
        blocks[match["lang"]].append(match["body"])
    return blocks


def mermaid_text(body: str) -> str:
    """The diagram inside a block, without its stamp comment and its fences."""
    body = STAMP.sub("", body)
    return re.sub(r"^`{3,}(mermaid)?\n|\n`{3,}\s*$", "", body.strip() + "\n").strip()


def diagram_problems(name: str, text: str) -> list[str]:
    """The French diagram blocks of a page that do not follow their English block."""
    blocks = only_blocks(text)
    if len(blocks["en"]) != len(blocks["fr"]):
        return [
            f"{name}: {len(blocks['en'])} English and {len(blocks['fr'])} French diagram blocks."
        ]
    problems = []
    for number, (english, french) in enumerate(
        zip(blocks["en"], blocks["fr"], strict=True), start=1
    ):
        stamp = STAMP.search(french)
        expected = diagram_hash(mermaid_text(english))
        if stamp is None:
            problems.append(f"{name}: French diagram {number} records no hash.")
        elif stamp[1] != expected:
            problems.append(
                f"{name}: French diagram {number} follows another English diagram "
                f"(recorded {stamp[1]}, the English diagram has {expected})."
            )
    return problems


def shown_id(message_id: str | tuple[str, ...]) -> str:
    """A short form of a message ID for a report (the singular of a plural message)."""
    singular = message_id if isinstance(message_id, str) else message_id[0]
    return singular.replace("\n", " ")[:60]


def message_problems(domain: str, pot: Path, po: Path) -> list[str]:
    """The messages of a French catalogue that do not follow the English one."""
    english = {(m.id, m.context): m for m in read_po(pot.open("rb")) if m.id}
    french = {(m.id, m.context): m for m in read_po(po.open("rb")) if m.id}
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


def app_problems(locales: Path, template: Path) -> list[str]:
    """The template check, then the missing and fuzzy entries, and the entries that the template no longer has, of each catalogue."""
    with tempfile.TemporaryDirectory() as folder:
        fresh = Path(folder) / "messages.pot"
        extract_template(fresh)
        problems = template_problems(template, fresh)
    for po in sorted(locales.glob("*/LC_MESSAGES/messages.po")):
        problems += message_problems(f"app/{po.parts[-3]}", template, po)
    return problems


def sync_problems(docs: Path, locale: Path, pot_dir: Path) -> list[str]:
    """Every way in which the French version of a page does not follow its English page."""
    pages = sources(docs)
    domains = {path.stem for path in locale.glob("*.po")}
    problems = []
    for name, page in pages.items():
        if only_blocks(page.read_text(encoding="utf-8"))["fr"]:
            domains.add(domain_of(name))
            problems += diagram_problems(name, page.read_text(encoding="utf-8"))
    for domain in sorted(domains):
        pot = pot_dir / f"{domain}.pot"
        po = locale / f"{domain}.po"
        if not pot.exists():
            problems.append(f"{domain}: the English pages have no such catalogue.")
        elif not po.exists():
            problems.append(f"{domain}: no French catalogue.")
        else:
            problems += message_problems(domain, pot, po)
    return problems


class PageParser(HTMLParser):
    """Collect the headings, the link targets and the diagrams of the article of a page."""

    def __init__(self) -> None:
        super().__init__()
        self.headings: list[int] = []
        self.ids: list[str] = []
        self.hrefs: list[str] = []
        self.diagrams: list[str] = []
        self.inside_article = False
        self.inside_diagram = False
        self.seen_article = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Record the heading, ID, link or diagram that a tag opens inside the article."""
        values = dict(attrs)
        if tag == "article":
            self.inside_article = self.seen_article = True
            return
        if not self.inside_article:
            return
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        if values.get("id"):
            self.ids.append(values["id"] or "")
        if tag == "a" and values.get("href") is not None:
            self.hrefs.append(values["href"] or "")
        if tag == "pre" and "mermaid" in (values.get("class") or "").split():
            self.inside_diagram = True
            self.diagrams.append("")

    def handle_endtag(self, tag: str) -> None:
        """Leave the article or the diagram at the end of its element."""
        if tag == "article":
            self.inside_article = False
        if tag == "pre":
            self.inside_diagram = False

    def handle_data(self, data: str) -> None:
        """Add the text to the current diagram."""
        if self.inside_diagram:
            self.diagrams[-1] += data


def node_ids(diagram: str) -> list[str]:
    """The sorted node IDs of a flowchart: the words outside labels and keywords."""
    text = re.sub(r"%%.*", "", diagram)
    text = re.sub(r'"[^"]*"', "", text)
    text = re.sub(r"\|[^|\n]*\|", " ", text)
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"[\[\(\{][^\[\]\(\)\{\}]*[\]\)\}]", " ", text)
    words = re.findall(r"[A-Za-z_][\w-]*", text)
    return sorted({word for word in words if word not in MERMAID_KEYWORDS})


def page_shape(html: str) -> dict[str, list]:
    """What a translation keeps of a built page: headings, diagram node IDs, link targets."""
    parser = PageParser()
    parser.feed(html)
    if not parser.seen_article:
        raise ValueError("no <article> element in the page")
    # A link inside the page is the number of its heading: the French slug differs.
    targets = [
        f"#{parser.ids.index(href[1:])}"
        if href.startswith("#") and href[1:] in parser.ids
        else href
        for href in parser.hrefs
    ]
    return {
        "headings": parser.headings,
        "diagram node IDs": [node_ids(diagram) for diagram in parser.diagrams],
        "link targets": targets,
    }


def shape_problems(name: str, english: str, french: str) -> list[str]:
    """The ways in which the French HTML of a page differs in structure from the English HTML."""
    first, second = page_shape(english), page_shape(french)
    return [
        f"{name}: the {kind} differ between English and French."
        for kind in first
        if first[kind] != second[kind]
    ]


def structure_problems(
    docs: Path, locale: Path, english: Path, french: Path
) -> list[str]:
    """The structure differences of every page that has a French version."""
    names = [
        name
        for name, page in sources(docs).items()
        if (locale / f"{domain_of(name)}.po").exists()
        or only_blocks(page.read_text(encoding="utf-8"))["fr"]
    ]
    problems = []
    for name in names:
        pages = [(root / f"{name}.html") for root in (english, french)]
        missing = [path for path in pages if not path.exists()]
        if missing:
            problems.append(f"{name}: {missing[0]} is not built.")
        else:
            problems += shape_problems(
                name,
                pages[0].read_text(encoding="utf-8"),
                pages[1].read_text(encoding="utf-8"),
            )
    return problems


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
    if command == "sync":
        return report(
            sync_problems(DOCS, LOCALE, POT),
            "Every French page follows its English page.",
        )
    if command == "app":
        return report(
            app_problems(APP_LOCALES, APP_TEMPLATE),
            "The app template and catalogues follow the code.",
        )
    if command == "structure":
        return report(
            structure_problems(DOCS, LOCALE, ENGLISH_HTML, FRENCH_HTML),
            "Every French page has the structure of its English page.",
        )
    if command == "diagram-hash" and len(argv) == 3:
        print(diagram_hash(Path(argv[2]).read_text(encoding="utf-8")))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
