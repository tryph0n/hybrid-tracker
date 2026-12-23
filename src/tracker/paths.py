"""The folders of the repository, found from the path of this file.

The module imports no other module of `tracker` and checks no folder, because
the image holds only some of them. A module that moves into a sub-package keeps
the same folders, because they come from here.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"
CURATION_DIR = ROOT / "curation"
CARDS_DIR = ROOT / "cards"
SNAPSHOT_DIR = ROOT / "data" / "snapshot"
STATIC_DIR = ROOT / "src" / "static"
APP_FONT = STATIC_DIR / "fonts" / "AtkinsonHyperlegibleNext-wght.woff2"
STREAMLIT_CONFIG = ROOT / ".streamlit" / "config.toml"
