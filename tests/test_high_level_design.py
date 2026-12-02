"""The high-level design page, in English and in French, names every job, source and permission of the code.

The README copies the English figure of the page.
"""

import importlib.util
import re

import pytest
import yaml
from babel.messages.pofile import read_po
from conftest import ROOT

from tracker.sources import REFERENCES, SOURCES

spec = importlib.util.spec_from_file_location(
    "check_translations", ROOT / "scripts" / "check_translations.py"
)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

PAGE = (ROOT / "docs" / "high-level-design.md").read_text(encoding="utf-8")
TEXT = re.sub(r"\s+", " ", PAGE)
CATALOGUE = ROOT / "docs" / "locale" / "fr" / "LC_MESSAGES" / "high-level-design.po"


def french_messages():
    """The messages of the French catalogue of the page, without its header."""
    return [message for message in read_po(CATALOGUE.open("rb")) if message.id]


def french_text() -> str:
    """The French text of the page: the translations and the French diagram."""
    diagrams = check.only_blocks(PAGE)["fr"]
    translated = [str(message.string) for message in french_messages()]
    return re.sub(r"\s+", " ", " ".join(translated + diagrams))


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


@pytest.mark.parametrize("language", ["English", "French"])
def test_page_names_every_job_source_and_reference(language):
    text = TEXT if language == "English" else french_text()
    jobs = list(workflow_jobs())
    keys = [*SOURCES, *REFERENCES]
    assert jobs
    assert keys
    missing_jobs = [name for name in jobs if name not in text]
    missing_keys = [key for key in keys if f"`{key}`" not in text]
    assert missing_jobs + missing_keys == []


def test_french_version_exists_and_leaves_no_sentence_in_english():
    assert CATALOGUE.exists(), "the page has no French catalogue"
    names = set(workflow_jobs())
    left_in_english = []
    for message in french_messages():
        assert message.string, f"untranslated: {message.id[:50]}"
        assert not message.fuzzy, f"fuzzy: {message.id[:50]}"
        prose = re.sub(r"`[^`]*`|\(https?://[^)]*\)", "", message.id)
        has_prose = len(re.findall(r"[A-Za-z]{2,}", prose)) > 1
        if has_prose and message.id not in names and message.string == message.id:
            left_in_english.append(message.id[:50])
    assert left_in_english == []
    assert check.diagram_problems("high-level-design", PAGE) == []
    assert check.only_blocks(PAGE)["fr"]


def test_the_readme_figure_is_the_english_figure_of_the_page():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    figures = re.findall(r"^```mermaid\n(.*?)^```$", readme, re.MULTILINE | re.DOTALL)
    english = check.only_blocks(PAGE)["en"]

    assert [figure.strip() for figure in figures] == [check.mermaid_text(english[0])]


def test_permissions_table_equals_the_workflow_permissions():
    expected = {
        name: {f"{scope}: {level}" for scope, level in granted.items()}
        for name, granted in workflow_jobs().items()
    }
    assert permissions_table() == expected
