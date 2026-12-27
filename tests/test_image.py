"""The image tag hashes the files the Dockerfile reads."""

import re

import yaml
from conftest import ROOT


def build_lines() -> list[str]:
    """Dockerfile instructions, with continuation lines joined."""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    return text.replace("\\\n", " ").splitlines()


def read_by_dockerfile() -> set[str]:
    """Sources of the COPY lines and of the bind mounts, plus the Dockerfile.

    .dockerignore is read too: it decides which files a COPY line copies.

    A COPY from another stage or image reads no file of the repository, and
    flags such as --chown are not paths.
    """
    paths = {"Dockerfile", ".dockerignore"}
    for line in build_lines():
        if line.startswith("COPY "):
            words = line.split()[1:]
            if any(word.startswith("--from=") for word in words):
                continue
            files = [word for word in words if not word.startswith("--")]
            paths.update(path.rstrip("/") for path in files[:-1])
        elif line.startswith("RUN "):
            paths.update(re.findall(r"type=bind,source=([^,\s]+)", line))
    return paths


def hashed_by_workflow() -> set[str]:
    text = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    match = re.search(r"git ls-tree HEAD ([^|]+)\|", text)
    assert match, "no git ls-tree line in deploy.yml"
    return set(match.group(1).split())


def test_image_tag_hashes_the_files_the_build_reads():
    assert hashed_by_workflow() == read_by_dockerfile()


def test_image_tag_and_build_carry_the_snapshot_revision():
    text = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert '"$files $snapshot_revision" | sha256sum' in text
    args = re.findall(
        r"SNAPSHOT_REVISION=\$\{\{ steps.image.outputs.snapshot_revision", text
    )
    assert len(args) == 2, "the scan build and the push build must both pass it"
    dockerfile = "\n".join(build_lines())
    assert "ARG SNAPSHOT_REVISION" in dockerfile
    assert "resolve/${SNAPSHOT_REVISION}/events.parquet" in dockerfile


def workflow(name):
    path = ROOT / ".github" / "workflows" / name
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_deploy_starts_on_a_change_of_each_file_the_tag_hashes():
    deploy = workflow("deploy.yml")
    paths = {path.removesuffix("/**") for path in deploy[True]["push"]["paths"]}
    assert paths == hashed_by_workflow() | {".github/workflows/deploy.yml"}


def test_the_image_is_published_only_after_the_checks_of_ci_pass():
    deploy = workflow("deploy.yml")["jobs"]
    assert deploy["checks"]["uses"] == "./.github/workflows/ci.yml"
    assert "checks" in deploy["image"]["needs"]
    condition = deploy["image"].get("if", "")
    assert not re.search(r"always\(\)|cancelled\(\)|failure\(\)", condition)
    assert "image" in deploy["deploy"]["needs"]
    triggers = workflow("ci.yml")[True]
    assert "workflow_call" in triggers
    assert "paths" not in triggers["push"]
    assert triggers["push"]["branches"] == ["main"]


def test_no_step_before_the_last_scan_holds_the_docker_hub_login():
    steps = workflow("deploy.yml")["jobs"]["image"]["steps"]
    last_scan = max(
        i
        for i, step in enumerate(steps)
        if step.get("uses", "").startswith("aquasecurity/trivy-action@")
    )
    for step in steps[: last_scan + 1]:
        assert "DOCKERHUB_TOKEN" not in step.get("env", {}), step["name"]
        assert "docker login" not in step.get("run", ""), step["name"]


def step_index(steps, name):
    return next(i for i, step in enumerate(steps) if step.get("name") == name)


def test_the_layers_are_compared_after_the_push_and_before_the_attestation_and_latest():
    steps = workflow("deploy.yml")["jobs"]["image"]["steps"]
    check = step_index(steps, "Check that the pushed image is the scanned image")
    assert (
        step_index(steps, "Publish the image with its provenance")
        < check
        < step_index(steps, "Attest the build provenance")
        < step_index(steps, "Move latest to the attested image")
    )
    assert steps[check]["if"] == "steps.image.outputs.published != 'true'"
    assert "${{ steps.push.outputs.digest }}" == steps[check]["env"]["DIGEST"]


def test_latest_moves_also_when_the_tag_is_already_published():
    steps = workflow("deploy.yml")["jobs"]["image"]["steps"]
    for name in ("Log in to Docker Hub", "Move latest to the attested image"):
        assert "if" not in steps[step_index(steps, name)], name


def test_the_scanned_image_is_started_after_the_scans_and_before_the_docker_hub_login():
    steps = workflow("deploy.yml")["jobs"]["image"]["steps"]
    start = step_index(steps, "Start the scanned image with no network")
    last_scan = max(
        i
        for i, step in enumerate(steps)
        if step.get("uses", "").startswith("aquasecurity/trivy-action@")
    )
    assert (
        last_scan
        < start
        < step_index(steps, "Log in to Docker Hub")
        < step_index(steps, "Publish the image with its provenance")
    )
    assert steps[start]["if"] == "steps.image.outputs.published != 'true'"
