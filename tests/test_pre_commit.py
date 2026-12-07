import yaml
from conftest import ROOT


def test_ruff_check_runs_before_format():
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text("utf-8"))
    local = next(repo for repo in config["repos"] if repo["repo"] == "local")
    ids = [hook["id"] for hook in local["hooks"]]
    assert ids.index("ruff-check") < ids.index("ruff-format")
