import re

from conftest import ROOT

import tracker


def test_changelog_lists_the_current_version():
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
    assert re.search(
        rf"^## \[{re.escape(tracker.__version__)}\]", changelog, re.MULTILINE
    )
