"""scripts/wait_for_container.sh: the wait of the Docker build check and of the image job.

A stub `docker` on the PATH answers `docker inspect NAME --format ...` with the
health status of a file and `docker logs NAME` with the log of a file, as the real
commands do for a started container.
"""

import subprocess
import time

import pytest
from conftest import ROOT

SCRIPT = ROOT / "scripts" / "wait_for_container.sh"
STUB = """#!/usr/bin/env bash
case "$1" in
  inspect) cat "$STUB_DIR/status" ;;
  logs) cat "$STUB_DIR/log" ;;
  *) exit 64 ;;
esac
"""


def wait(tmp_path, mode, status, log, started_ago, limit):
    """Run the script against the stub; return the finished process."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(STUB, encoding="utf-8")
    docker.chmod(0o755)
    (tmp_path / "status").write_text(status + "\n", encoding="utf-8")
    (tmp_path / "log").write_text(log, encoding="utf-8")
    started = int(time.time()) - started_ago
    return subprocess.run(
        ["bash", str(SCRIPT), mode, "box", str(started), str(limit)],
        env={"PATH": f"{bin_dir}:/usr/bin:/bin", "STUB_DIR": str(tmp_path)},
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize(
    ("mode", "status", "log", "started_ago", "limit", "code", "message"),
    [
        ("health", "healthy", "", 0, 120, 0, "container health: healthy"),
        ("health", "starting", "boot line\n", 200, 120, 1, "boot line"),
        ("warmup", "", "start: Warm-up done\n", 0, 90, 0, "the box container logged"),
        ("warmup", "", "start: Warm-up failed\n", 0, 90, 1, "start: Warm-up failed"),
        ("warmup", "", "only a boot line\n", 100, 90, 1, "only a boot line"),
    ],
    ids=[
        "healthy",
        "health-limit-passed",
        "warmup-done",
        "warmup-failed",
        "warmup-limit-passed",
    ],
)
def test_the_wait_ends_on_its_signal_or_its_limit_and_prints_the_log_on_failure(
    tmp_path, mode, status, log, started_ago, limit, code, message
):
    result = wait(tmp_path, mode, status, log, started_ago, limit)
    assert result.returncode == code
    assert message in result.stdout


@pytest.mark.parametrize("arguments", [["health"], ["other", "box", "0", "1"]])
def test_a_wrong_call_fails_with_the_usage_code(arguments):
    result = subprocess.run(
        ["bash", str(SCRIPT), *arguments], check=False, capture_output=True, text=True
    )
    assert result.returncode == 2
