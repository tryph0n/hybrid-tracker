"""The high-level design page names every job and source, and the permissions of the jobs.

The README copies the figure at the top of the page. The figure of the daily run names
jobs of `data.yml`.
"""

import re

from conftest import ROOT
from docs_helpers import diagrams
from workflow_helpers import WORKFLOWS, workflow

from tracker.sources import REFERENCES, SOURCES

PAGE = (ROOT / "docs" / "high-level-design.md").read_text(encoding="utf-8")
TEXT = re.sub(r"\s+", " ", PAGE)
DEFAULT = {"contents: read"}
"""The permissions that the page states for a job outside its table."""


def workflow_jobs() -> list[tuple[str, str, set[str]]]:
    """Each job of each workflow file: the file, the display name and the permissions.

    The permissions are the block of the job, else the one of the file. Two files can
    hold a job with the same name, so the names are not unique.
    """
    jobs = []
    for path in WORKFLOWS:
        content = workflow(path.name)
        for key, job in content["jobs"].items():
            block = job.get("permissions", content["permissions"])
            permissions = {f"{scope}: {level}" for scope, level in block.items()}
            jobs.append((path.name, job.get("name", key), permissions))
    return jobs


def permissions_table() -> list[tuple[str, set[str]]]:
    """Each row of the table of the permissions section: a job and its permissions."""
    section = PAGE.split("\n## Trust boundaries and permissions\n")[1].split("\n## ")[0]
    rows = [line for line in section.splitlines() if line.startswith("| ")][2:]
    cells = [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]
    return [
        (name, set(re.findall(r"`([^`]+)`", granted))) for name, granted, _ in cells
    ]


def test_page_names_every_job_source_and_reference():
    jobs = [name for _, name, _ in workflow_jobs()]
    keys = [*SOURCES, *REFERENCES]
    assert jobs
    assert keys
    missing_jobs = [name for name in jobs if name not in TEXT]
    missing_keys = [key for key in keys if f"`{key}`" not in TEXT]
    assert missing_jobs + missing_keys == []


def test_the_readme_figure_is_the_english_figure_of_the_page():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert diagrams(readme) == diagrams(PAGE)[:1]


def test_the_daily_run_figure_names_only_jobs_of_the_data_workflow():
    figure = diagrams(PAGE)[1]
    named = set(re.findall(r'"Job: ([^"<]+)', figure))
    jobs = {job["name"] for job in workflow("data.yml")["jobs"].values()}

    assert named
    assert named - jobs == set()


def test_permissions_table_holds_every_job_that_leaves_the_default():
    jobs = workflow_jobs()
    rows = permissions_table()
    stated = dict(rows)

    not_as_stated = [
        (file, name, permissions)
        for file, name, permissions in jobs
        if permissions != stated.get(name, DEFAULT)
    ]
    exceptions = {name for _, name, permissions in jobs if permissions != DEFAULT}

    assert not_as_stated == []
    assert sorted(name for name, _ in rows) == sorted(exceptions)
