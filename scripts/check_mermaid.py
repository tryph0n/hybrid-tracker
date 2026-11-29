"""Fail when a Mermaid diagram of the built docs has a syntax error.

The docs build does not parse a diagram: the browser of the reader does. This
script takes the text of each diagram out of the built HTML, so it sees every
page, the generated architecture page and any translated page included, and
parses each one with mermaid-cli. It first checks that the Mermaid that
mermaid-cli installed is the `mermaid_version` of docs/conf.py, the version
that the pages render with.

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

ROOT = Path(__file__).resolve().parents[1]
CONF = ROOT / "docs" / "conf.py"
HTML = ROOT / "docs" / "_build" / "html"
TOOL = ROOT / "scripts" / "mermaid"


class DiagramParser(HTMLParser):
    """Collect the text of each `<pre class="mermaid">` element."""

    def __init__(self) -> None:
        super().__init__()
        self.diagrams: list[str] = []
        self.inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "pre" and "mermaid" in (dict(attrs).get("class") or "").split():
            self.inside = True
            self.diagrams.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "pre":
            self.inside = False

    def handle_data(self, data: str) -> None:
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


def main() -> int:
    pinned = pinned_version(CONF.read_text(encoding="utf-8"))
    installed = installed_version()
    if installed != pinned:
        print(f"Mermaid {installed} is installed, docs/conf.py pins {pinned}.")
        return 1
    found = [
        (page.relative_to(HTML), diagram)
        for page in sorted(HTML.rglob("*.html"))
        for diagram in diagrams_of(page.read_text(encoding="utf-8"))
    ]
    if not found:
        print(f"No diagram found in {HTML}: build the docs first.")
        return 1
    mmdc = TOOL / "node_modules" / ".bin" / "mmdc"
    failed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for number, (page, diagram) in enumerate(found, start=1):
            source = Path(tmp) / f"{number}.mmd"
            source.write_text(diagram, encoding="utf-8")
            result = subprocess.run(
                [
                    mmdc,
                    "--puppeteerConfigFile",
                    TOOL / "puppeteer.json",
                    "--input",
                    source,
                    "--output",
                    Path(tmp) / f"{number}.svg",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                failed += 1
                print(f"Syntax error in diagram {number} of {page}:")
                print("\n".join((result.stderr or result.stdout).splitlines()[:8]))
    print(f"Mermaid {installed} parsed {len(found) - failed} of {len(found)} diagrams.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
