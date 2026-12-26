"""Values that several files share must agree: the files are compared, none is copied."""

import re
import tomllib
from pathlib import PurePosixPath

import pandas as pd
import pytest
import yaml
from conftest import ROOT
from test_image import workflow

from tracker.display import hub
from tracker.paths import SNAPSHOT_DIR
from tracker.sources import DATASETS
from tracker.store import DEFAULT_HF_REPO, HF_REPO_VAR

OIDC = "HF_OIDC_RESOURCE"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def oidc_steps():
    """Each step of data.yml that signs in to Hugging Face, as (job/step, step)."""
    return [
        (f"{job_name}/{step['name']}", step)
        for job_name, job in workflow("data.yml")["jobs"].items()
        for step in job.get("steps", [])
        if OIDC in step.get("env", {})
    ]


def expected_repository(step):
    publish = re.search(r"tracker publish (\w+)", step.get("run", ""))
    if publish:
        return DATASETS[publish.group(1)]
    return step["env"].get(HF_REPO_VAR, DEFAULT_HF_REPO)


@pytest.mark.parametrize(
    ("path", "pattern"),
    [
        ("Dockerfile", r"huggingface\.co/datasets/([^/\s]+/[^/\s]+)/resolve/"),
        (
            ".github/workflows/deploy.yml",
            r"huggingface\.co/api/datasets/([^/\s]+/[^/\s]+)/commits/",
        ),
    ],
)
def test_the_image_reads_the_nc_dataset_of_the_code(path, pattern):
    assert re.findall(pattern, read(path)) == [DATASETS["nc"]]


@pytest.mark.parametrize(
    ("name", "step"), oidc_steps(), ids=[name for name, _ in oidc_steps()]
)
def test_each_hf_sign_in_of_data_names_the_repository_the_step_uses(name, step):
    assert step["env"][OIDC] == f"datasets/{expected_repository(step)}"


def minor(version):
    return tuple(int(part) for part in version.split(".")[:2])


def python_minors():
    """Python version of each file that names one, other than .python-version."""
    from_lines = re.findall(
        r"^FROM python:(\d+\.\d+)", read("Dockerfile"), re.MULTILINE
    )
    assert len(from_lines) == 2, "expected a builder stage and a runtime stage"
    readthedocs = yaml.safe_load(read(".readthedocs.yaml"))
    return {
        "Dockerfile builder": from_lines[0],
        "Dockerfile runtime": from_lines[1],
        ".readthedocs.yaml": readthedocs["build"]["tools"]["python"],
    }


@pytest.mark.parametrize("file", list(python_minors()))
def test_python_minor_of_each_file_is_the_one_of_python_version(file):
    local = read(".python-version").strip()
    assert minor(python_minors()[file]) == minor(local)


def test_requires_python_floor_is_not_above_python_version():
    local = read(".python-version").strip()
    requires = tomllib.loads(read("pyproject.toml"))["project"]["requires-python"]
    floor = re.fullmatch(r">=(\d+\.\d+)", requires)
    assert floor, "expected a '>=X.Y' floor in requires-python"
    assert minor(floor.group(1)) <= minor(local)


def test_the_snapshot_that_the_image_writes_is_the_one_the_page_reads(tmp_path):
    dockerfile = read("Dockerfile")
    events = re.search(
        r"^ADD \S+ \S+ \./(\S+/events\.parquet)$", dockerfile, re.MULTILINE
    )
    info = re.search(r"printf '(.*?)' .*? > (\S+)", dockerfile)
    assert events
    assert info
    events_path = PurePosixPath(events.group(1))
    info_path = PurePosixPath(info.group(2))
    assert ROOT / events_path.parent == SNAPSHOT_DIR
    assert info_path.parent == events_path.parent
    assert info_path.name == hub.SNAPSHOT_INFO
    pd.DataFrame({"event_id": ["a:1"]}).to_parquet(tmp_path / events_path.name)
    line = info.group(1).replace("\\n", "\n") % ("a" * 40, "2026-12-01")
    (tmp_path / info_path.name).write_text(line, encoding="utf-8")
    published = hub.read_snapshot(tmp_path)
    assert (published.revision, published.date) == ("a" * 40, "2026-12-01")


def package_name(requirement):
    return re.match(r"[A-Za-z0-9_.-]+", requirement).group().replace("_", "-")


def build_requirement_names():
    requires = tomllib.loads(read("pyproject.toml"))["build-system"]["requires"]
    return [package_name(r) for r in requires]


@pytest.mark.parametrize("name", build_requirement_names())
def test_each_build_requirement_has_one_exact_version_and_a_hash(name):
    """A build requirement is hash-checked only when its pin gives hashes."""
    constraints = tomllib.loads(read("pyproject.toml"))["tool"]["uv"][
        "build-constraint-dependencies"
    ]
    pins = [
        c
        for c in constraints
        if isinstance(c, dict) and package_name(c["requirement"]) == name
    ]
    assert len(pins) == 1, f"{name} needs one build constraint with hashes"
    assert re.search(r"==\d+(\.\d+)*$", pins[0]["requirement"])
    assert pins[0]["hashes"]
    assert all(h.startswith("sha256:") for h in pins[0]["hashes"])
