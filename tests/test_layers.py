"""The import rules: the layers of `src/tracker` (parent issue #374), the dashboard, and the files of `src/` that may import Streamlit."""

import ast
from pathlib import Path

import pytest
from conftest import ROOT
from streamlit.errors import StreamlitAPIException
from streamlit.string_util import validate_material_icon

from app import blocks

SRC = ROOT / "src"
PACKAGE = SRC / "tracker"
APP_PACKAGE = "app"
FRONT_END_FILES = {"streamlit_app.py", "start.py"}
SOURCE_TEXTS = "app.source_texts."
KERNEL = {
    "addresses",
    "errors",
    "clock",
    "paths",
    "layout",
    "summary",
    "schema",
    "store",
    "provenance",
    "records",
    "http",
    "countries",
    "curation",
    "text",
    "periods",
    "gnss_cells",
    "method",
}
ALLOWED = {
    "kernel": {"kernel"},
    "adapters": {"kernel", "adapters"},
    "registry": {"kernel", "adapters"},
    "data run": {"kernel", "adapters", "registry", "data run"},
    "display": {"kernel", "registry", "display"},
    "command line": {
        "kernel",
        "adapters",
        "registry",
        "data run",
        "display",
        "command line",
    },
    "dashboard": {"kernel", "registry", "display", "dashboard"},
}
SOURCE_TEXTS_MAY_IMPORT = {"adapters"}
"""The layers that a module of `app/source_texts/` may import besides the
dashboard rule: each text reads a value from the adapter that sets it."""


def module_name(path: Path) -> str:
    """The dotted name of a file under `src/`."""
    return ".".join(path.relative_to(SRC).with_suffix("").parts).removesuffix(
        ".__init__"
    )


def module_names() -> set[str]:
    return {module_name(path) for path in PACKAGE.rglob("*.py")}


def dashboard_files() -> list[Path]:
    """The files of the dashboard: `src/app/` and the two entry points."""
    return sorted(
        [*(SRC / APP_PACKAGE).rglob("*.py"), *(SRC / name for name in FRONT_END_FILES)]
    )


def layer_of(module: str) -> str | None:
    parts = module.split(".")
    if parts[0] == APP_PACKAGE or f"{parts[0]}.py" in FRONT_END_FILES:
        return "dashboard"
    if parts[0] != "tracker":
        return None
    if parts == ["tracker"] or (len(parts) == 2 and parts[1] in KERNEL):
        return "kernel"
    if parts[:2] == ["tracker", "sources"]:
        return "registry" if len(parts) == 2 else "adapters"
    return {
        "reference": "adapters",
        "pipeline": "data run",
        "display": "display",
        "cli": "command line",
    }.get(parts[1])


def imported_modules(tree: ast.AST, known: set[str]) -> list[str]:
    """Internal modules imported anywhere in a syntax tree."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            found.append("relative")
        elif isinstance(node, ast.ImportFrom) and node.module == APP_PACKAGE:
            found.extend(f"{APP_PACKAGE}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                name = f"{node.module}.{alias.name}"
                found.append(name if name in known else node.module)
        elif isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
    return [
        name
        for name in found
        if name == "relative" or layer_of(name) or name.split(".")[0] == "tracker"
    ]


def violations(module: str, source: str, known: set[str]) -> list[str]:
    """One message for each import that the layer rule does not allow."""
    layer = layer_of(module)
    if layer is None:
        return [f"{module} has no layer: give it one in tests/test_layers.py"]
    allowed = ALLOWED[layer] | (
        SOURCE_TEXTS_MAY_IMPORT if module.startswith(SOURCE_TEXTS) else set()
    )
    problems = []
    for target in imported_modules(ast.parse(source), known):
        if target == "relative":
            problems.append(f"{module} uses a relative import")
        elif (target_layer := layer_of(target)) is None:
            problems.append(f"{module} imports {target}, which has no layer")
        elif target_layer not in allowed:
            problems.append(f"{module} ({layer}) imports {target} ({target_layer})")
    return problems


def test_each_module_of_the_package_follows_the_layer_rule():
    known = module_names()
    problems = []
    for path in sorted(PACKAGE.rglob("*.py")):
        problems += violations(
            module_name(path), path.read_text(encoding="utf-8"), known
        )
    assert problems == []


def test_each_file_of_the_dashboard_follows_the_dashboard_rule():
    known = module_names()
    problems = []
    for path in dashboard_files():
        problems += violations(
            module_name(path), path.read_text(encoding="utf-8"), known
        )
    assert problems == []


KNOWN = {
    "tracker",
    "tracker.clock",
    "tracker.sources",
    "tracker.sources.stanford",
    "tracker.sources.leiden",
    "tracker.pipeline.ingest",
    "tracker.display.hub",
    "tracker.display.i18n",
    "tracker.cli",
    "tracker.reference.actors",
}


@pytest.mark.parametrize(
    ("module", "source", "message"),
    [
        pytest.param(
            "tracker.clock",
            "from tracker.sources import leiden",
            "tracker.clock (kernel) imports tracker.sources.leiden (adapters)",
            id="kernel-imports-adapter",
        ),
        pytest.param(
            "tracker.sources.leiden",
            "from tracker.sources import CONTEXT_TABLES",
            "tracker.sources.leiden (adapters) imports tracker.sources (registry)",
            id="adapter-imports-registry",
        ),
        pytest.param(
            "tracker.sources",
            "from tracker.pipeline import ingest",
            "tracker.sources (registry) imports tracker.pipeline.ingest (data run)",
            id="registry-imports-data-run",
        ),
        pytest.param(
            "tracker.pipeline.ingest",
            "import tracker.display.hub",
            "tracker.pipeline.ingest (data run) imports tracker.display.hub (display)",
            id="data-run-imports-display",
        ),
        pytest.param(
            "tracker.display.hub",
            "from tracker.pipeline import ingest",
            "tracker.display.hub (display) imports tracker.pipeline.ingest (data run)",
            id="display-imports-data-run",
        ),
        pytest.param(
            "tracker.display.hub",
            "def f():\n    from tracker.sources import stanford",
            "tracker.display.hub (display) imports tracker.sources.stanford (adapters)",
            id="display-imports-adapter-inside-a-function",
        ),
        pytest.param(
            "tracker.display.credits",
            "import app.cache",
            "tracker.display.credits (display) imports app.cache (dashboard)",
            id="display-imports-app-module",
        ),
        pytest.param(
            "tracker.display.credits",
            "from app import cache",
            "tracker.display.credits (display) imports app.cache (dashboard)",
            id="display-imports-app-package-member",
        ),
        pytest.param(
            "tracker.display.credits",
            "from app.cache import SOURCE_NAMES",
            "tracker.display.credits (display) imports app.cache (dashboard)",
            id="display-imports-name-of-app-module",
        ),
        pytest.param(
            "tracker.clock",
            "def f():\n    import app.text",
            "tracker.clock (kernel) imports app.text (dashboard)",
            id="kernel-imports-app-module-named-like-a-kernel-one",
        ),
        pytest.param(
            "app.page_data",
            "from tracker.sources.base import ContextSource",
            "app.page_data (dashboard) imports tracker.sources.base (adapters)",
            id="dashboard-imports-adapter",
        ),
        pytest.param(
            "app.page_actors",
            "from tracker.reference.actors import SOURCE",
            "app.page_actors (dashboard) imports tracker.reference.actors (adapters)",
            id="dashboard-imports-reference-adapter",
        ),
        pytest.param(
            "app.source_texts",
            "from tracker.reference import actors",
            "app.source_texts (dashboard) imports tracker.reference.actors (adapters)",
            id="the-source-texts-package-itself-has-no-exception",
        ),
        pytest.param(
            "app.page_data",
            "from tracker.pipeline import ingest",
            "app.page_data (dashboard) imports tracker.pipeline.ingest (data run)",
            id="dashboard-imports-data-run",
        ),
        pytest.param(
            "app.page_data",
            "def f():\n    from tracker import cli",
            "app.page_data (dashboard) imports tracker.cli (command line)",
            id="dashboard-imports-command-line-inside-a-function",
        ),
        pytest.param(
            "streamlit_app",
            "import tracker.pipeline.ingest",
            "streamlit_app (dashboard) imports tracker.pipeline.ingest (data run)",
            id="entry-point-imports-data-run",
        ),
        pytest.param(
            "start",
            "from tracker.reference import actors",
            "start (dashboard) imports tracker.reference.actors (adapters)",
            id="image-entry-imports-adapter",
        ),
        pytest.param(
            "app.source_texts.eodi",
            "from tracker.pipeline import ingest",
            "app.source_texts.eodi (dashboard) imports tracker.pipeline.ingest (data run)",
            id="source-text-imports-data-run",
        ),
        pytest.param(
            "tracker.cli",
            "import start",
            "tracker.cli (command line) imports start (dashboard)",
            id="package-imports-entry-point",
        ),
    ],
)
def test_an_import_that_the_layer_forbids_fails_with_both_layers(
    module, source, message
):
    assert violations(module, source, KNOWN) == [message]


@pytest.mark.parametrize(
    ("module", "source"),
    [
        pytest.param("tracker.clock", "import tracker.clock", id="kernel"),
        pytest.param(
            "tracker.sources.leiden",
            "from tracker.sources import stanford\nfrom tracker import clock",
            id="adapters",
        ),
        pytest.param(
            "tracker.sources",
            "from tracker.sources import stanford",
            id="registry",
        ),
        pytest.param(
            "tracker.pipeline.ingest",
            "from tracker.sources import CONTEXT_TABLES",
            id="data-run",
        ),
        pytest.param(
            "tracker.display.hub",
            "from tracker.sources import CONTEXT_TABLES",
            id="display",
        ),
        pytest.param(
            "tracker.cli",
            "from tracker.display import hub\nfrom tracker.pipeline import ingest",
            id="command-line",
        ),
        pytest.param(
            "app.page_data",
            "from tracker.display.i18n import gettext\n"
            "from tracker.sources import SOURCES\n"
            "from tracker import clock\n"
            "from app import blocks\n"
            "def f():\n    from app.cache import load",
            id="dashboard-page",
        ),
        pytest.param(
            "streamlit_app",
            "from app import blocks\nfrom tracker.display import hub",
            id="entry-point",
        ),
        pytest.param(
            "app.source_texts.geonames",
            "from tracker.reference import geonames\nfrom app.data_sections import Item",
            id="source-text-reads-its-adapter",
        ),
    ],
)
def test_an_import_that_the_layer_allows_passes(module, source):
    assert violations(module, source, KNOWN) == []


@pytest.mark.parametrize(
    ("module", "source", "message"),
    [
        pytest.param(
            "tracker.newmodule",
            "import tracker.clock",
            "tracker.newmodule has no layer: give it one in tests/test_layers.py",
            id="module-without-a-layer",
        ),
        pytest.param(
            "tracker.clock",
            "from . import errors",
            "tracker.clock uses a relative import",
            id="relative-import",
        ),
        pytest.param(
            "tracker.clock",
            "import tracker.newmodule",
            "tracker.clock imports tracker.newmodule, which has no layer",
            id="import-of-a-module-without-a-layer",
        ),
    ],
)
def test_an_unplaced_module_and_a_relative_import_fail_with_the_module_name(
    module, source, message
):
    assert violations(module, source, KNOWN) == [message]


def imports_streamlit(source: str) -> bool:
    """Whether a source file imports Streamlit, at any depth."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names = [node.module or ""]
        else:
            continue
        if any(name.split(".")[0] == "streamlit" for name in names):
            return True
    return False


def streamlit_importers(src: Path) -> set[str]:
    """Paths under `src` of the files that import Streamlit and may not."""
    found = set()
    for path in src.rglob("*.py"):
        relative = path.relative_to(src)
        if relative.parts[0] == "app" or relative.as_posix() in FRONT_END_FILES:
            continue
        if imports_streamlit(path.read_text(encoding="utf-8")):
            found.add(relative.as_posix())
    return found


def test_only_the_entry_points_and_the_app_package_import_streamlit():
    assert streamlit_importers(SRC) == set()


@pytest.mark.parametrize(
    ("path", "source", "found"),
    [
        pytest.param("streamlit_app.py", "import streamlit", False, id="entry-point"),
        pytest.param("start.py", "import streamlit", False, id="image-entry"),
        pytest.param("app/page.py", "import streamlit", False, id="app-package"),
        pytest.param("tracker/clean.py", "import json", False, id="no-streamlit"),
        pytest.param(
            "tracker/start.py", "import streamlit", True, id="entry-name-in-subfolder"
        ),
        pytest.param("other.py", "import streamlit", True, id="import"),
        pytest.param("other.py", "import streamlit as st", True, id="import-as"),
        pytest.param("other.py", "from streamlit import cache_data", True, id="from"),
        pytest.param("other.py", "from streamlit.web import cli", True, id="from-sub"),
        pytest.param(
            "tracker/late.py",
            "def f():\n    if True:\n        import streamlit.web",
            True,
            id="nested-submodule",
        ),
    ],
)
def test_a_file_outside_the_front_end_that_imports_streamlit_is_found(
    tmp_path, path, source, found
):
    target = tmp_path / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source)
    assert streamlit_importers(tmp_path) == ({path} if found else set())


LINK_AND_BUTTON_CALLS = {
    "page_link",
    "button",
    "download_button",
    "link_button",
    "form_submit_button",
}


def icon_problems(source: str) -> list[str]:
    """Describe each link or button call of a source with no icon or an unknown one.

    A call is matched by the name of the attribute, so `st.button` and
    `column.button` count the same.
    """
    problems = []
    for node in ast.walk(ast.parse(source)):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in LINK_AND_BUTTON_CALLS
        ):
            continue
        icons = [kw.value for kw in node.keywords if kw.arg == "icon"]
        where = f"line {node.lineno}: {node.func.attr}"
        if not icons or (isinstance(icons[0], ast.Constant) and icons[0].value is None):
            problems.append(f"{where} has no icon")
        elif isinstance(icons[0], ast.Constant):
            try:
                validate_material_icon(icons[0].value)
            except StreamlitAPIException:
                problems.append(f"{where} has an unknown icon {icons[0].value}")
    return problems


def test_each_link_and_button_of_the_app_has_a_known_material_icon():
    files = [*(SRC / "app").rglob("*.py"), SRC / "streamlit_app.py"]
    problems = [
        f"{path.relative_to(SRC)} {problem}"
        for path in sorted(files)
        for problem in icon_problems(path.read_text(encoding="utf-8"))
    ]
    assert problems == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param('st.page_link(p, icon=":material/map:")', [], id="with-icon"),
        pytest.param("st.button('a')", ["line 1: button has no icon"], id="on-st"),
        pytest.param(
            "row.container().download_button('a')",
            ["line 1: download_button has no icon"],
            id="on-a-container",
        ),
        pytest.param(
            "col.link_button('a', 'u', icon=None)",
            ["line 1: link_button has no icon"],
            id="icon-none",
        ),
        pytest.param(
            "f.form_submit_button('a')",
            ["line 1: form_submit_button has no icon"],
            id="form-submit",
        ),
        pytest.param(
            'st.button("a", icon=":material/no_such_icon_name:")',
            ["line 1: button has an unknown icon :material/no_such_icon_name:"],
            id="unknown-name",
        ),
        pytest.param("st.button('a', icon=choice)", [], id="icon-from-a-name"),
        pytest.param("st.markdown('a')", [], id="other-call"),
    ],
)
def test_the_icon_check_finds_a_missing_none_or_unknown_icon(source, expected):
    assert icon_problems(source) == expected


ICON_CONSTANTS = {
    name: value for name, value in vars(blocks).items() if name.endswith("_ICON")
}


@pytest.mark.parametrize("name", sorted(ICON_CONSTANTS))
def test_each_icon_constant_of_the_app_is_a_known_material_icon(name):
    validate_material_icon(ICON_CONSTANTS[name])


TEXT_CALLS = {"markdown", "caption"}
TEXT_PAGES = [
    "page_about.py",
    "page_credits.py",
    "page_data.py",
    "page_privacy.py",
    "data_limits.py",
    "data_method_limits.py",
    "data_places.py",
    "data_sections.py",
    "data_sources.py",
    "data_steps.py",
    "data_unused_sources.py",
    "source_shares.py",
]


def text_width_problems(source: str) -> list[str]:
    """Describe each `markdown` or `caption` call of a source whose width is not `TEXT_WIDTH`.

    A call is matched by the name of the attribute, so `st.markdown` and
    `box.markdown` count the same.
    """
    problems = []
    for node in ast.walk(ast.parse(source)):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in TEXT_CALLS
        ):
            continue
        widths = [kw.value for kw in node.keywords if kw.arg == "width"]
        where = f"line {node.lineno}: {node.func.attr}"
        if not widths:
            problems.append(f"{where} has no width")
        elif not (isinstance(widths[0], ast.Name) and widths[0].id == "TEXT_WIDTH"):
            problems.append(f"{where} has a width other than TEXT_WIDTH")
    return problems


def test_each_text_call_of_the_text_pages_has_the_one_text_width():
    problems = [
        f"{name} {problem}"
        for name in TEXT_PAGES
        for problem in text_width_problems(
            (SRC / "app" / name).read_text(encoding="utf-8")
        )
    ]
    assert problems == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param("st.markdown('a', width=TEXT_WIDTH)", [], id="with-width"),
        pytest.param("st.caption('a')", ["line 1: caption has no width"], id="on-st"),
        pytest.param(
            "box.markdown('a')", ["line 1: markdown has no width"], id="on-a-container"
        ),
        pytest.param(
            "st.markdown('a', width=700)",
            ["line 1: markdown has a width other than TEXT_WIDTH"],
            id="other-value",
        ),
        pytest.param(
            "box.caption('a', width=OTHER_WIDTH)",
            ["line 1: caption has a width other than TEXT_WIDTH"],
            id="other-name",
        ),
        pytest.param("st.info('a')", [], id="other-call"),
    ],
)
def test_the_width_check_finds_a_missing_or_other_width(source, expected):
    assert text_width_problems(source) == expected
