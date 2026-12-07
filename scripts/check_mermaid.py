"""Fail when a Mermaid diagram of the built docs has a syntax error.

The docs build does not parse a diagram: the browser of the reader does. This
script takes the text of each diagram out of the built HTML, so it sees every
page, the generated architecture page and any translated page included, and
parses each one with mermaid-cli. It reads the English build and the French
build (docs/_build/html-fr, see scripts/check_translations.py). It first
checks that the Mermaid that mermaid-cli installed is the `mermaid_version` of
docs/conf.py, the version that the pages render with, that the override of
scripts/mermaid/package.json holds the same version, and that the installed
mermaid-cli accepts it in its `mermaid` range.

Usage (from the repository root, after the English and the French docs builds):
    npm ci --prefix scripts/mermaid
    uv run python scripts/check_mermaid.py
"""

import json
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONF = ROOT / "docs" / "conf.py"
HTML = ROOT / "docs" / "_build" / "html"
FRENCH_HTML = ROOT / "docs" / "_build" / "html-fr"
TOOL = ROOT / "scripts" / "mermaid"
PARSE_MARKERS = (
    "Parse error",
    "Lexical error",
    "Parsing failed",
    "UnknownDiagramError",
)


class DiagramParser(HTMLParser):
    """Collect the text of each `<pre class="mermaid">` element."""

    def __init__(self) -> None:
        super().__init__()
        self.diagrams: list[str] = []
        self.inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Start a new diagram at each `<pre class="mermaid">`."""
        if tag == "pre" and "mermaid" in (dict(attrs).get("class") or "").split():
            self.inside = True
            self.diagrams.append("")

    def handle_endtag(self, tag: str) -> None:
        """Leave the diagram at the end of a `<pre>` element."""
        if tag == "pre":
            self.inside = False

    def handle_data(self, data: str) -> None:
        """Add the text to the current diagram."""
        if self.inside:
            self.diagrams[-1] += data


def diagrams_of(page: str) -> list[str]:
    """The diagram texts of one HTML page."""
    parser = DiagramParser()
    parser.feed(page)
    return parser.diagrams


def pinned_version(conf: str) -> str:
    """The `mermaid_version` that docs/conf.py sets."""
    match = re.search(r'^mermaid_version = "([^"]+)"', conf, re.MULTILINE)
    if match is None:
        raise ValueError("mermaid_version not found in docs/conf.py")
    return match.group(1)


def installed_version() -> str:
    """The Mermaid version that mermaid-cli installed in the check folder."""
    path = TOOL / "node_modules" / "mermaid" / "package.json"
    return str(json.loads(path.read_text(encoding="utf-8"))["version"])


def tool_package(*parts: str) -> dict:
    """The parsed package.json of the check folder, or of a package installed in it."""
    path = TOOL.joinpath(*parts, "package.json")
    return json.loads(path.read_text(encoding="utf-8"))


def pin_problem(
    pinned: str, override: str | None, cli_version: str, cli_range: str | None
) -> str | None:
    """The message for a pin that the check cannot trust, or None when the pins agree.

    The range must be a caret range of a version from 1.0.0 (`^12.2.0`), the form
    that mermaid-cli declares; any other form cannot be read.
    """
    if override != pinned:
        return (
            f"overrides.mermaid in scripts/mermaid/package.json is {override}, "
            f"mermaid_version in docs/conf.py is {pinned}."
        )
    if re.fullmatch(r"\d+\.\d+\.\d+", pinned) is None:
        return f"Cannot read the pinned Mermaid version {pinned}: expected X.Y.Z."
    match = re.fullmatch(r"\^([1-9]\d*)\.(\d+)\.(\d+)", cli_range or "")
    if match is None:
        return (
            f"Cannot read the mermaid range of mermaid-cli {cli_version} "
            f"({cli_range}): expected a caret range such as ^12.2.0."
        )
    lower = tuple(int(part) for part in match.groups())
    pin = tuple(int(part) for part in pinned.split("."))
    if pin[0] != lower[0] or pin < lower:
        return (
            f"mermaid-cli {cli_version} needs mermaid {cli_range}, "
            f"docs/conf.py pins {pinned}."
        )
    return None


def numbered_diagrams(html: Path) -> list[tuple[Path, int, str]]:
    """Each diagram with its page and its number in that page, from 1."""
    return [
        (page.relative_to(html), number, diagram)
        for page in sorted(html.rglob("*.html"))
        for number, diagram in enumerate(
            diagrams_of(page.read_text(encoding="utf-8")), start=1
        )
    ]


def is_syntax_error(output: str) -> bool:
    """Whether the mmdc error text is a Mermaid parser error and not, for example, a missing browser."""
    return any(marker in output for marker in PARSE_MARKERS)


def main() -> int:
    """Parse each diagram of the built docs with mermaid-cli and give the exit status."""
    pinned = pinned_version(CONF.read_text(encoding="utf-8"))
    installed = installed_version()
    if installed != pinned:
        print(f"Mermaid {installed} is installed, docs/conf.py pins {pinned}.")
        return 1
    cli = tool_package("node_modules", "@mermaid-js/mermaid-cli")
    problem = pin_problem(
        pinned,
        tool_package().get("overrides", {}).get("mermaid"),
        cli["version"],
        cli.get("dependencies", {}).get("mermaid"),
    )
    if problem:
        print(problem)
        return 1
    found = []
    for build in (HTML, FRENCH_HTML):
        in_build = numbered_diagrams(build)
        if not in_build:
            print(f"No diagram found in {build}: build the docs first.")
            return 1
        print(f"Reading {len(in_build)} diagrams of the build {build.name}.")
        found += [(build.name / page, number, text) for page, number, text in in_build]
    mmdc = TOOL / "node_modules" / ".bin" / "mmdc"
    failed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for index, (page, number, diagram) in enumerate(found):
            source = Path(tmp) / f"{index}.mmd"
            source.write_text(diagram, encoding="utf-8")
            result = subprocess.run(
                [
                    mmdc,
                    "--puppeteerConfigFile",
                    TOOL / "puppeteer.json",
                    "--input",
                    source,
                    "--output",
                    Path(tmp) / f"{index}.svg",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                failed += 1
                output = result.stderr or result.stdout
                label = (
                    "Syntax error" if is_syntax_error(output) else "mermaid-cli failed"
                )
                print(f"{label} in diagram {number} of {page}:")
                print("\n".join(output.splitlines()[:8]))
    print(f"Mermaid {installed} parsed {len(found) - failed} of {len(found)} diagrams.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
