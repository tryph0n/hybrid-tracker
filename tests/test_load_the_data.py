"""The examples of the page "Load the data", on a small local copy of the open dataset.

The Python examples run here with no network. The `curl` examples run only in
scripts/check_examples.py, on the real service, because a fake of it proves nothing.
"""

import importlib.util
import re

import pandas as pd
import pytest
from conftest import ROOT

from tracker.pipeline.card import render_card, versions_path
from tracker.schema import PUBLISHED_COLUMNS
from tracker.sources import DATASETS, REFERENCES, SOURCES, dataset_url

spec = importlib.util.spec_from_file_location(
    "check_examples", ROOT / "scripts" / "check_examples.py"
)
check_examples = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_examples)

PAGE = check_examples.PAGE.read_text(encoding="utf-8")
PYTHON = [
    code for language, code in check_examples.examples_of(PAGE) if language == "python"
]
PRINTED = ["3", "1", "[('air', 2), ('sabotage', 1)]", "4"]
"""What each Python example prints on the rows below, in the order of the page."""

NEWEST_ROWS = [
    {"domain": "air", "cluster_id": "a:1", "is_canonical": True},
    {"domain": "air", "cluster_id": "a:1", "is_canonical": False},
    {"domain": "air", "cluster_id": "a:2", "is_canonical": True},
    {"domain": "sabotage", "cluster_id": "b:1", "is_canonical": True},
]
TAGGED_ROWS = NEWEST_ROWS[:1]
TAGS_WITHOUT_EVENTS = {"1.0.0", "2.0.0", "2.1.0"}


@pytest.fixture
def local_hub(tmp_path, monkeypatch):
    """A folder with the open dataset, and one more folder for each tag with events.

    The rows of a tag are not the newest ones, so an example that ignores its tag
    prints another number.
    """
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    dataset = tmp_path / DATASETS["open"]
    versions = re.findall(
        r"^### (\S+)$", versions_path("open").read_text(), re.MULTILINE
    )
    folders = {dataset: NEWEST_ROWS} | {
        dataset.with_name(f"{dataset.name}@v{version}"): TAGGED_ROWS
        for version in set(versions) - TAGS_WITHOUT_EVENTS
    }
    for folder, rows in folders.items():
        folder.mkdir(parents=True)
        frame = pd.DataFrame(rows, columns=PUBLISHED_COLUMNS)
        frame.to_parquet(folder / "events.parquet")
    (dataset / "README.md").write_text(render_card("open", {"events.parquet"}))
    return tmp_path


def run_offline(code, local_hub):
    """Run a Python example with each address of the Hub read as a local folder."""
    local = code.replace("hf://datasets/", "").replace(
        "INSTALL httpfs; LOAD httpfs;", ""
    )
    assert not re.search("://|INSTALL", local), "this example needs the network"
    return check_examples.run("python", local, local_hub)


@pytest.mark.parametrize(
    ("code", "printed"),
    # An example with no line in PRINTED stops the collection, so none goes untested.
    list(zip(PYTHON, PRINTED, strict=True)),
    ids=["pandas", "pinned", "duckdb", "datasets"],
)
def test_each_python_example_prints_the_result_that_its_rows_give(
    local_hub, code, printed
):
    result = run_offline(code, local_hub)

    assert result.stdout.strip() == printed, result.stderr


def test_the_pinned_example_fails_on_a_tag_that_does_not_exist(local_hub):
    (pinned,) = [code for code in PYTHON if "@v" in code]

    result = run_offline(re.sub(r"@v[\d.]+", "@v9.9.9", pinned), local_hub)

    assert result.returncode != 0
    assert "FileNotFoundError" in result.stderr


def test_a_block_in_a_language_that_nothing_runs_is_refused():
    with pytest.raises(ValueError, match="sql"):
        check_examples.examples_of("```sql\nSELECT 1\n```\n")


@pytest.mark.parametrize(
    ("page", "status", "said"),
    [
        ("```bash\necho '{\"rows\": [1]}'\n```\n", 0, "OK"),
        ("```bash\necho '{\"rows\": []}'\n```\n", 1, "no row"),
        ("```bash\necho '<html>'\n```\n", 1, "not JSON"),
        ("```bash\nprintf 'error: 422' >&2; exit 22\n```\n", 1, "error: 422"),
        ("```bash\nprintf 'error: 504' >&2; exit 22\n```\n", 0, "::warning::"),
        ("```bash\nprintf 'too slow' >&2; exit 28\n```\n", 0, "::warning::"),
        ("```python\nraise SystemExit('error: 504')\n```\n", 1, "error: 504"),
        ("```python\npass\n```\n", 1, "prints nothing"),
        ("No example.\n", 1, ""),
    ],
    ids=[
        "rows",
        "answer-without-rows",
        "answer-that-is-not-json",
        "refused-request",
        "gateway-error",
        "timeout",
        "python-failure",
        "nothing-printed",
        "no-example",
    ],
)
def test_the_run_fails_on_a_wrong_example_and_only_warns_when_the_service_is_down(
    tmp_path, monkeypatch, capsys, page, status, said
):
    path = tmp_path / "page.md"
    path.write_text(page, encoding="utf-8")
    monkeypatch.setattr(check_examples, "PAGE", path)

    assert check_examples.main() == status
    assert said in capsys.readouterr().out


def test_the_run_names_an_example_that_does_not_end_in_time(
    tmp_path, monkeypatch, capsys
):
    path = tmp_path / "page.md"
    path.write_text("```bash\nsleep 60\n```\n", encoding="utf-8")
    monkeypatch.setattr(check_examples, "PAGE", path)
    monkeypatch.setattr(check_examples, "TIMEOUT", 0.1)

    assert check_examples.main() == 1
    said = capsys.readouterr().out
    assert "Example 1 of page.md" in said
    assert "did not end in 0.1 seconds" in said


@pytest.mark.parametrize(
    ("family", "licence"), [("open", "CC BY 4.0"), ("nc", "CC BY-NC 4.0")]
)
def test_the_page_gives_each_licence_and_links_the_credit_lines_of_each_card(
    family, licence
):
    card = render_card(family, {"events.parquet"})
    headings = {
        heading.lower().replace(" ", "-")
        for heading in re.findall(r"^## (.+)$", card, re.MULTILINE)
    }
    url = re.escape(dataset_url(family))
    anchors = set(re.findall(rf"\({url}#([a-z-]+)\)", PAGE))

    assert re.search(rf"\({url}\) \| {re.escape(licence)} \|", PAGE)
    assert {"sources-and-licence", "citation"} <= anchors
    assert anchors <= headings


def test_the_page_copies_no_credit_line():
    text = " ".join(PAGE.split())
    credited = [*SOURCES.values(), *REFERENCES.values()]

    assert [item.title for item in credited if item.citation in text] == []
