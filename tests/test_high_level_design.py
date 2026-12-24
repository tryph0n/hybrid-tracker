"""The high-level design page names every job, source and permission of the code.

The README copies the figure at the top of the page.
"""

import re

import yaml
from conftest import ROOT

from tracker.sources import REFERENCES, SOURCES

PAGE = (ROOT / "docs" / "high-level-design.md").read_text(encoding="utf-8")
TEXT = re.sub(r"\s+", " ", PAGE)
MERMAID = re.compile(r"^```mermaid\n(.*?)^```$", re.MULTILINE | re.DOTALL)


def workflow_jobs() -> dict[str, dict]:
    """Each job display name with its permissions: its own block, else the file's."""
    jobs = {}
    for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml")):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        for key, job in workflow["jobs"].items():
            granted = job.get("permissions", workflow.get("permissions"))
            assert granted is not None, f"{key} has no permissions"
            jobs[job.get("name", key)] = granted
    return jobs


def permissions_table() -> dict[str, set[str]]:
    rows = [line for line in PAGE.splitlines() if line.startswith("| ")][2:]
    cells = [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]
    return {name: set(re.findall(r"`([^`]+)`", granted)) for name, granted, _ in cells}


def test_page_names_every_job_source_and_reference():
    jobs = list(workflow_jobs())
    keys = [*SOURCES, *REFERENCES]
    assert jobs
    assert keys
    missing_jobs = [name for name in jobs if name not in TEXT]
    missing_keys = [key for key in keys if f"`{key}`" not in TEXT]
    assert missing_jobs + missing_keys == []


def test_the_readme_figure_is_the_english_figure_of_the_page():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert MERMAID.findall(readme) == MERMAID.findall(PAGE)[:1]


def test_permissions_table_equals_the_workflow_permissions():
    expected = {
        name: {f"{scope}: {level}" for scope, level in granted.items()}
        for name, granted in workflow_jobs().items()
    }
    assert permissions_table() == expected
