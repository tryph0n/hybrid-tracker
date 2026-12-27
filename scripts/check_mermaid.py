"""Fail when a Mermaid diagram of the built docs has a syntax error.

The docs build does not parse a diagram: the browser of the reader does. This
script takes the text of each diagram out of the built HTML of
docs/_build/html, so it sees every page, and parses each one with mermaid-cli.
It first checks that the Mermaid that mermaid-cli installed is the
`mermaid_version` of docs/conf.py, the version that the pages render with, that
the override of scripts/mermaid/package.json holds the same version, and that
the installed mermaid-cli accepts it in its `mermaid` range. Each message names
its fix.

Usage (from the repository root, after the docs build):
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

from tracker.paths import ROOT

CONF = ROOT / "docs" / "conf.py"
HTML = ROOT / "docs" / "_build" / "html"
TOOL = ROOT / "scripts" / "mermaid"
PARSE_MARKERS = (
    "Parse error",
    "Lexical error",
    "Parsing failed",
    "UnknownDiagramError",
)
INSTALL = "`npm ci --prefix scripts/mermaid`"
UPDATE_LOCKFILE = (
    "`npm install --package-lock-only --ignore-scripts --prefix scripts/mermaid`"
)
PIN_FIX = (
    "Fix: write one version, as X.Y.Z, in mermaid_version of docs/conf.py and in "
    f"overrides.mermaid of scripts/mermaid/package.json, then run {UPDATE_LOCKFILE}."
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
        raise ValueError(
            "mermaid_version not found in docs/conf.py. "
            'Fix: write the line `mermaid_version = "X.Y.Z"` there.'
        )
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
    pinned: str,
    override: str | None,
    installed: str,
    cli_version: str,
    cli_range: str | None,
) -> str | None:
    """The message for a pin that the check cannot trust, or None when the pins agree.

    The two pins come before the installed version: a new install cannot repair pins
    that differ. The range must be a caret range of a version from 1.0.0 (`^12.2.0`),
    the form that mermaid-cli declares; any other form cannot be read.
    """
    if override != pinned:
        return (
            f"overrides.mermaid in scripts/mermaid/package.json is {override}, "
            f"mermaid_version in docs/conf.py is {pinned}. {PIN_FIX}"
        )
    if re.fullmatch(r"\d+\.\d+\.\d+", pinned) is None:
        return (
            f"Cannot read the pinned Mermaid version {pinned}: expected X.Y.Z. "
            f"{PIN_FIX}"
        )
    if installed != pinned:
        return (
            f"Mermaid {installed} is installed, docs/conf.py pins {pinned}. "
            f"Fix: run {INSTALL}."
        )
    match = re.fullmatch(r"\^([1-9]\d*)\.(\d+)\.(\d+)", cli_range or "")
    if match is None:
        return (
            f"Cannot read the mermaid range of mermaid-cli {cli_version} "
            f"({cli_range}): expected a caret range such as ^12.2.0. Fix: write "
            "another version of mermaid-cli in scripts/mermaid/package.json, then run "
            f"{UPDATE_LOCKFILE} and {INSTALL}, or make `pin_problem` in "
            "scripts/check_mermaid.py read this form."
        )
    lower = tuple(int(part) for part in match.groups())
    pin = tuple(int(part) for part in pinned.split("."))
    if pin[0] != lower[0] or pin < lower:
        return (
            f"mermaid-cli {cli_version} needs mermaid {cli_range}, "
            f"docs/conf.py pins {pinned}. Fix: write a Mermaid version of this range "
            "in docs/conf.py and in overrides.mermaid of scripts/mermaid/package.json, "
            "or another version of mermaid-cli in that package.json, then run "
            f"{UPDATE_LOCKFILE} and {INSTALL}."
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


def diagram_problem(name: str, output: str) -> str:
    """The message for a diagram that mermaid-cli refuses, above its error text.

    Args:
        name: The diagram, as "diagram 1 of html/page.html".
        output: The error text of mermaid-cli. It tells a Mermaid parser error from
            another failure: a missing browser, or a diagram that parses and does
            not render.
    """
    if any(marker in output for marker in PARSE_MARKERS):
        return (
            f"Syntax error in {name}. "
            "Fix: correct the text of the diagram in the source of the page:"
        )
    return (
        f"mermaid-cli failed on {name}. "
        f"Fix: if Chromium is missing, run {INSTALL}, else correct the cause that "
        "this error names, in the diagram or in the tool:"
    )


def main() -> int:
    """Parse each diagram of the built docs with mermaid-cli and give the exit status."""
    pinned = pinned_version(CONF.read_text(encoding="utf-8"))
    installed = installed_version()
    cli = tool_package("node_modules", "@mermaid-js/mermaid-cli")
    problem = pin_problem(
        pinned,
        tool_package().get("overrides", {}).get("mermaid"),
        installed,
        cli["version"],
        cli.get("dependencies", {}).get("mermaid"),
    )
    if problem:
        print(problem)
        return 1
    found = numbered_diagrams(HTML)
    if not found:
        print(f"No diagram found in {HTML}: build the docs first.")
        return 1
    print(f"Reading {len(found)} diagrams of the build {HTML.name}.")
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
                name = f"diagram {number} of {HTML.name / page}"
                print(diagram_problem(name, output))
                print("\n".join(output.splitlines()[:8]))
    print(f"Mermaid {installed} parsed {len(found) - failed} of {len(found)} diagrams.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
