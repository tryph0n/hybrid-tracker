"""The workflow files of the repository."""

from typing import Any

import yaml
from conftest import ROOT

WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))


def workflow(name: str) -> dict[Any, Any]:
    """The content of one workflow file. YAML reads its key `on` as `True`."""
    path = ROOT / ".github" / "workflows" / name
    return yaml.safe_load(path.read_text(encoding="utf-8"))
