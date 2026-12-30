"""The rule on custom CSS of record 0005: a check of each CSS string of the app."""

import ast
import re
from collections import Counter
from pathlib import Path

import pytest
from conftest import ROOT

SRC = ROOT / "src"
STREAMLIT_DIR = ROOT / ".streamlit"

KEY_CLASS = re.compile(r"^\.st-key-[A-Za-z0-9_-]+$")
STYLE_BLOCK = re.compile(r"<style\s*>(.*?)</style\s*>", re.DOTALL | re.IGNORECASE)
RULE = re.compile(r"[^{}]+\{[^{}]*\}")
FORBIDDEN_IN_VALUE = re.compile(
    r"var\(|light-dark\(|prefers-color-scheme", re.IGNORECASE
)
LAYOUT_PROPERTIES = {
    "width",
    "height",
    "min-width",
    "max-width",
    "min-height",
    "max-height",
    "overflow",
    "overflow-x",
    "overflow-y",
    "margin",
    "margin-top",
    "margin-right",
    "margin-bottom",
    "margin-left",
    "padding",
    "padding-top",
    "padding-right",
    "padding-bottom",
    "padding-left",
    "gap",
    "row-gap",
    "column-gap",
    "align-items",
    "align-content",
    "align-self",
    "justify-content",
    "justify-items",
    "justify-self",
    "place-content",
    "place-items",
    "place-self",
}
CSS_FUNCTIONS: set[str] = set()
COMPONENT_EXCEPTION = "src/app/points_map.py"
"""The one module that may use a custom component: the exception of record 0005."""
MARKUP_USES = Counter(
    {
        "src/app/language.py::render": 1,
        "src/app/page_incidents.py::draw_panel": 1,
        "src/app/print_charts.py::render": 1,
        "src/app/section_links.py::render": 1,
        "src/app/where.py::layer_controls": 1,
    }
)


def css_problems(css: str) -> list[str]:
    """Describe each part of a CSS string that breaks points 2 to 4 of the rule.

    Args:
        css: The string that a function sends with `st.html`, as the function
            returns it (not its source code).
    """
    problems = []
    rest = STYLE_BLOCK.sub("", css)
    if rest.strip():
        problems.append(f"outside the style blocks: {rest.strip()!r}")
    for body in STYLE_BLOCK.findall(css):
        if FORBIDDEN_IN_VALUE.search(body):
            problems.append("uses var(, light-dark( or prefers-color-scheme")
        unread = RULE.sub("", body)
        if unread.strip():
            problems.append(f"not a flat rule: {unread.strip()!r}")
        for rule in RULE.findall(body):
            selectors, _, declarations = rule.rstrip("}").partition("{")
            for selector in selectors.split(","):
                if not KEY_CLASS.match(selector.strip()):
                    problems.append(
                        f"selector is not one key class: {selector.strip()!r}"
                    )
            for declaration in declarations.split(";"):
                if not declaration.strip():
                    continue
                name = declaration.partition(":")[0].strip().lower()
                if name not in LAYOUT_PROPERTIES:
                    problems.append(f"property is not a layout property: {name!r}")
    return problems


def style_literals(node: ast.AST, function: str | None = None) -> list[str | None]:
    """List the function that holds each string literal with `<style`, None outside any."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        function = node.name
    found: list[str | None] = []
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and "<style" in node.value.lower()
    ):
        found.append(function)
    for child in ast.iter_child_nodes(node):
        found.extend(style_literals(child, function))
    return found


def css_functions(root: Path) -> set[str]:
    """List each function under a folder with a string literal that holds `<style`.

    A literal outside any function counts under its file. The names are
    `<path from the folder's parent>::<function>`.
    """
    found = set()
    for path in sorted(root.rglob("*.py")):
        name = path.relative_to(root.parent).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found.update(f"{name}::{f}" if f else name for f in style_literals(tree))
    return found


MARKUP_NAMES = {"html", "iframe"}


def markup_use_functions(
    node: ast.AST, aliases: set[str], function: str | None = None
) -> list[str | None]:
    """List the function that holds each use of `html` or `iframe`, None outside any.

    A use counts when it is an attribute named `html` or `iframe` (`st.html`,
    `st.iframe`, `components.v1.html`, `column.html`), called or only read
    (`show = st.html`, `partial(st.html)`), a name that a source imports as one
    of them from Streamlit under any alias or by `*`, or that import itself, so
    a module that passes the function on is listed too.
    """
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        function = node.name
    found: list[str | None] = []
    if (
        (isinstance(node, ast.Attribute) and node.attr in MARKUP_NAMES)
        or (isinstance(node, ast.Name) and node.id in aliases)
        or (
            isinstance(node, ast.ImportFrom)
            and (node.module or "").split(".")[0] == "streamlit"
            and any(alias.name in MARKUP_NAMES | {"*"} for alias in node.names)
        )
    ):
        found.append(function)
    for child in ast.iter_child_nodes(node):
        found.extend(markup_use_functions(child, aliases, function))
    return found


def markup_uses(root: Path) -> Counter[str]:
    """Count each use of `html` or `iframe` under a folder, as `<path>::<function>`."""
    found: Counter[str] = Counter()
    for path in sorted(root.rglob("*.py")):
        name = path.relative_to(root.parent).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        aliases = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and (node.module or "").split(".")[0] == "streamlit"
            ):
                for alias in node.names:
                    if alias.name == "*":
                        aliases |= MARKUP_NAMES
                    elif alias.name in MARKUP_NAMES:
                        aliases.add(alias.asname or alias.name)
        found.update(
            f"{name}::{f}" if f else name for f in markup_use_functions(tree, aliases)
        )
    return found


def components_users(root: Path) -> set[str]:
    """List each file under a folder that uses `streamlit.components`.

    A file counts for an import of `streamlit.components` or of a name from it,
    for `from streamlit import components` under any alias or by `*`, and for any
    attribute named `components` (`st.components.v1.html`), which fails closed.
    """
    found = set()
    for path in sorted(root.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            module = getattr(node, "module", None) or ""
            if (
                (
                    isinstance(node, ast.Import)
                    and any(
                        alias.name.startswith("streamlit.components")
                        for alias in node.names
                    )
                )
                or (
                    isinstance(node, ast.ImportFrom)
                    and (
                        module.startswith("streamlit.components")
                        or (
                            module == "streamlit"
                            and any(
                                alias.name in {"components", "*"}
                                for alias in node.names
                            )
                        )
                    )
                )
                or (isinstance(node, ast.Attribute) and node.attr == "components")
            ):
                found.add(path.relative_to(root.parent).as_posix())
    return found


def components_outside_exception(root: Path) -> set[str]:
    """List each file that uses a custom component, except the module of the exception."""
    return components_users(root) - {COMPONENT_EXCEPTION}


def stray_css_problems(src: Path, streamlit_dir: Path) -> list[str]:
    """Describe each file that could send CSS with no function to check it."""
    problems = []
    for path in sorted(src.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        if "unsafe_allow_html" in path.read_text(encoding="utf-8", errors="ignore"):
            problems.append(f"{path.relative_to(src.parent)} holds unsafe_allow_html")
    for folder in (src, streamlit_dir):
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            where = path.relative_to(src.parent)
            if path.suffix.lower() == ".css":
                problems.append(f"{where} is a CSS file")
            elif (
                path.suffix != ".py"
                and "<style"
                in path.read_text(encoding="utf-8", errors="ignore").lower()
            ):
                problems.append(f"{where} holds a style tag")
    return problems


@pytest.mark.parametrize(
    "css",
    [
        pytest.param('<link rel="stylesheet" href="app.css">', id="link"),
        pytest.param(
            "<style>.st-key-box button { width: 1px; }</style>", id="part-after-key"
        ),
        pytest.param("<style>.st-key-box { color: red; }</style>", id="colour"),
        pytest.param(
            "<style>.st-key-box { min-width: var(--w); }</style>", id="var-in-layout"
        ),
        pytest.param(
            "<style>@media (max-width: 600px) { .st-key-box { width: 1px; } }</style>",
            id="at-rule",
        ),
        pytest.param(
            "<style>.st-key-a, .st-key-b c { width: 1px; }</style>", id="list-part"
        ),
    ],
)
def test_the_check_reports_a_part_that_breaks_the_rule(css):
    assert css_problems(css) != []


def test_the_check_accepts_flat_layout_rules_on_key_classes():
    css = (
        "\n<STYLE>.st-key-a, .st-key-b { overflow-x: auto; Min-Width: 2px }"
        "</style>\n<style>.st-key-c { gap: 1px; }</style>"
    )
    assert css_problems(css) == []


def test_each_css_function_of_the_app_is_on_the_list():
    assert css_functions(SRC) == CSS_FUNCTIONS, (
        "Give the new function a test that runs css_problems on its output, "
        "then add it to CSS_FUNCTIONS."
    )


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param(
            "def f():\n    return '<style>a{}</style>'",
            {"src/m.py::f"},
            id="in-function",
        ),
        pytest.param(
            "def f():\n    return '<STYLE>a{}</STYLE>'",
            {"src/m.py::f"},
            id="upper-case",
        ),
        pytest.param(
            "def f(x):\n    return f'<style>{x}</style>'",
            {"src/m.py::f"},
            id="f-string",
        ),
        pytest.param("CSS = '<style>a{}</style>'", {"src/m.py"}, id="outside-function"),
        pytest.param(
            "def f(h):\n    h.html('<script>x=1</script>', unsafe_allow_javascript=True)",
            set(),
            id="language-script",
        ),
    ],
)
def test_the_scan_finds_each_function_that_holds_a_style_tag(
    tmp_path, source, expected
):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.py").write_text(source)
    assert css_functions(tmp_path / "src") == expected


def test_no_file_of_the_app_can_send_css_outside_a_checked_function():
    assert stray_css_problems(SRC, STREAMLIT_DIR) == []


@pytest.mark.parametrize(
    ("path", "text", "found"),
    [
        pytest.param(
            "src/m.py", "st.markdown(x, unsafe_allow_html=True)", True, id="html"
        ),
        pytest.param("src/a.css", "a { width: 1px; }", True, id="css-in-src"),
        pytest.param(".streamlit/a.CSS", "a { width: 1px; }", True, id="css-in-config"),
        pytest.param("src/page.html", "<STYLE>a{}</STYLE>", True, id="html-file"),
        pytest.param(".streamlit/config.toml", "# <style>", True, id="toml"),
        pytest.param("src/m.py", "x = '<style>'", False, id="py-style-is-for-the-scan"),
    ],
)
def test_a_stray_css_file_or_html_call_is_found(tmp_path, path, text, found):
    (tmp_path / "src").mkdir()
    (tmp_path / ".streamlit").mkdir()
    (tmp_path / path).write_text(text)
    assert (
        stray_css_problems(tmp_path / "src", tmp_path / ".streamlit") != []
    ) is found


def test_each_html_or_iframe_use_of_the_app_is_on_the_list():
    new = markup_uses(SRC) - MARKUP_USES
    assert not new, (
        f"{sorted(new)} use html or iframe. Review its markup against the six points of "
        "record 0005 (no style attribute), then add it to MARKUP_USES."
    )


def test_each_html_or_iframe_use_on_the_list_is_still_in_the_app():
    gone = MARKUP_USES - markup_uses(SRC)
    assert not gone, (
        f"{sorted(gone)} no longer use html or iframe: remove them from MARKUP_USES."
    )


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param(
            "def f():\n    components.v1.html('a')",
            {"src/m.py::f": 1},
            id="components",
        ),
        pytest.param(
            "from streamlit import html as show\n\ndef f():\n    show('a')",
            {"src/m.py": 1, "src/m.py::f": 1},
            id="alias",
        ),
        pytest.param(
            "from streamlit.components.v1 import html\n\ndef f():\n    html('a')",
            {"src/m.py": 1, "src/m.py::f": 1},
            id="imported-name",
        ),
        pytest.param(
            "def f():\n    show = st.html\n    show('a')",
            {"src/m.py::f": 1},
            id="read-not-called",
        ),
        pytest.param(
            "from streamlit import *\n\ndef f():\n    html('a')",
            {"src/m.py": 1, "src/m.py::f": 1},
            id="star-import",
        ),
        pytest.param(
            "def f():\n    st.iframe('a')", {"src/m.py::f": 1}, id="iframe-attribute"
        ),
        pytest.param(
            "from streamlit import iframe as frame\n\ndef f():\n    frame('a')",
            {"src/m.py": 1, "src/m.py::f": 1},
            id="iframe-alias",
        ),
        pytest.param(
            "from streamlit import *\n\ndef f():\n    iframe('a')",
            {"src/m.py": 1, "src/m.py::f": 1},
            id="iframe-star-import",
        ),
        pytest.param("st.html('a')", {"src/m.py": 1}, id="outside-function"),
        pytest.param(
            "def f():\n    st.html('a')\n    st.html('b')",
            {"src/m.py::f": 2},
            id="two-uses-in-one-function",
        ),
        pytest.param(
            "import html\n\ndef f():\n    return html.escape('a')", {}, id="stdlib"
        ),
        pytest.param("def html(a):\n    return a\n\nhtml('a')", {}, id="own-name"),
    ],
)
def test_the_markup_scan_finds_each_use_of_html_or_iframe_under_any_name(
    tmp_path, source, expected
):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.py").write_text(source)
    assert markup_uses(tmp_path / "src") == expected


def test_no_file_of_the_app_uses_a_custom_component_of_streamlit():
    users = components_outside_exception(SRC)
    assert not users, (
        f"{sorted(users)} use streamlit.components or an attribute named "
        "components. A custom component takes raw CSS: change point 2 of "
        "record 0005 before it ships."
    )


def test_the_module_of_the_exception_still_uses_a_custom_component():
    assert COMPONENT_EXCEPTION in components_users(SRC), (
        f"{COMPONENT_EXCEPTION} no longer uses a component: remove the exception from "
        "record 0005 and from this file."
    )


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("import streamlit.components.v1", id="import-module"),
        pytest.param("import streamlit.components.v1 as c", id="import-as"),
        pytest.param("from streamlit.components.v1 import html", id="from-module"),
        pytest.param("from streamlit import components", id="from-package"),
        pytest.param("from streamlit import *", id="star-import"),
        pytest.param("from streamlit import components as c", id="from-package-as"),
        pytest.param(
            "import streamlit as s\ns.components.v2.component", id="attribute"
        ),
    ],
)
def test_the_components_scan_finds_each_way_to_reach_streamlit_components(
    tmp_path, source
):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.py").write_text(source)
    assert components_users(tmp_path / "src") == {"src/m.py"}


def test_the_components_scan_ignores_other_streamlit_use(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.py").write_text(
        "import streamlit as st\nfrom streamlit import cache_data\nst.write('a')"
    )
    assert components_users(tmp_path / "src") == set()


def test_only_the_module_of_the_exception_may_use_a_custom_component(tmp_path):
    app = tmp_path / "src" / "app"
    app.mkdir(parents=True)
    source = "from streamlit import components\n"
    (app / "points_map.py").write_text(source)
    assert components_outside_exception(tmp_path / "src") == set()
    (app / "where.py").write_text(source)
    assert components_outside_exception(tmp_path / "src") == {"src/app/where.py"}
