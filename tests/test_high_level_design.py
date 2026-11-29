"""The high-level design page names every job, source and permission of the code."""

import re

import yaml
from conftest import ROOT

from tracker.sources import REFERENCES, SOURCES

PAGE = (ROOT / "docs" / "high-level-design.md").read_text(encoding="utf-8")
TEXT = re.sub(r"\s+", " ", PAGE)


def workflow_jobs() -> dict[str, dict]:
    jobs = {}
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for key, job in yaml.safe_load(path.read_text(encoding="utf-8"))[
            "jobs"
        ].items():
            jobs[job.get("name", key)] = job
    return jobs


def permissions_table() -> dict[str, set[str]]:
    rows = [line for line in PAGE.splitlines() if line.startswith("| ")][2:]
    cells = [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]
    return {name: set(re.findall(r"`([^`]+)`", granted)) for name, granted, _ in cells}


def test_page_names_every_job_source_and_reference():
    names = [*workflow_jobs(), *SOURCES, *REFERENCES]
    assert names
    assert [name for name in names if name not in TEXT] == []


def test_permissions_table_equals_the_workflow_permissions():
    own = {
        name: {f"{scope}: {level}" for scope, level in job["permissions"].items()}
        for name, job in workflow_jobs().items()
        if "permissions" in job
    }
    assert own
    assert permissions_table() == own
