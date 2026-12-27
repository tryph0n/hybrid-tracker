"""Sphinx configuration.

See https://www.sphinx-doc.org/en/master/usage/configuration.html
"""

import ast
import datetime
import functools
import io
import os
import re
import tokenize
from pathlib import Path

from docutils import nodes as docutils_nodes
from sphinx.application import Sphinx

from tracker.countries import country_name
from tracker.display.site import preview_url

SOURCE_DIR = Path(__file__).resolve().parents[1] / "src" / "tracker"
SCHEMA = SOURCE_DIR / "schema.py"

project = "Europe Hybrid Incidents Tracker"
author = "Samy Antoine SAAD"
copyright = f"2026, {author}"

extensions = [
    "autoapi.extension",
    "myst_parser",
    "sphinx.ext.napoleon",
    "sphinxcontrib.mermaid",
    "sphinxext.opengraph",
]
myst_enable_extensions = ["linkify", "substitution", "tasklist"]
# Only a text with http:// or https:// becomes a link: .py and .md are also
# country domains, so a file name would become one.
myst_linkify_fuzzy_links = False
myst_heading_anchors = 3
myst_fence_as_directive = ["mermaid"]
# Pinned so that the diagrams render the same way at each build.
mermaid_version = "12.4.0"
# Mermaid 12 defaults to the ELK layout and the neo look for flowcharts; keep
# the Dagre layout and the classic look of Mermaid 11. startOnLoad stays false:
# the extension starts the render itself.
# wrappingWidth stops Mermaid 12 from wrapping the labels that 11 kept on one line.
# useMaxWidth false writes the natural size on each diagram: _static/mermaid.css
# keeps it and only shrinks a diagram that is wider than the text.
mermaid_init_config = {
    "startOnLoad": False,
    "layout": "dagre",
    "look": "classic",
    "flowchart": {"wrappingWidth": 1000, "useMaxWidth": False},
}
# Grey in both themes: a colour has no meaning in a diagram. The dark theme of
# Mermaid, which the extension uses on a dark page, is grey already.
mermaid_light_theme = "neutral"
exclude_patterns = ["_build"]
# Docstrings use single backticks for code, as Markdown does.
default_role = "literal"
# Keep the straight quotes of docstrings and comments, as in the code.
smartquotes = False

# AutoAPI parses the source without importing it. Only the tracker package: the
# Streamlit page is a script.
autoapi_dirs = ["../src/tracker"]
autoapi_options = ["members", "undoc-members", "show-module-summary"]

html_theme = "furo"
html_title = project
html_static_path = ["_static"]
html_css_files = ["checklist.css", "mermaid.css", "tables.css"]
# Set by Read the Docs; empty in local and CI builds.
html_baseurl = os.environ.get("READTHEDOCS_CANONICAL_URL", "")

# Link previews: https://sphinxext-opengraph.readthedocs.io/en/latest/
# The og:url of a page is its published address. The image is the one of the
# front page, at its public address with a hash of the file, so the docs and the
# front page share one image. With an empty base address (local and CI builds)
# the extension writes a relative og:url and does not warn.
ogp_site_url = html_baseurl
ogp_image = preview_url()
# The extension sets twitter:card only for the cards that it draws itself.
ogp_custom_meta_tags = ['<meta name="twitter:card" content="summary_large_image" />']


@functools.cache
def assignments(path: Path) -> dict[str, ast.expr]:
    """The top-level assignments of a module, read without importing it."""
    return {
        node.targets[0].id: node.value
        for node in ast.parse(path.read_text("utf-8")).body
        if isinstance(node, ast.Assign)
    }


def module_constants(path: Path, *keys: str) -> dict[str, object]:
    """The named constants of a module, read without importing it.

    Reads a literal, a tuple of literals, `timedelta(days=N)` as the number N
    and `date(Y, M, D)` as a date.
    """
    nodes = assignments(path)
    values = {}
    for key in keys:
        node = nodes[key]
        func = (
            node.func.id
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            else None
        )
        if func == "timedelta" and [k.arg for k in node.keywords] == ["days"]:
            values[key] = ast.literal_eval(node.keywords[0].value)
        elif func == "date" and not node.keywords:
            values[key] = datetime.date(*map(ast.literal_eval, node.args))
        else:
            values[key] = ast.literal_eval(node)
    return values


def number_range(bounds: tuple[float, float]) -> str:
    """A range as "34 to 72"."""
    return f"{bounds[0]:.0f} to {bounds[1]:.0f}"


@functools.cache
def line_comments(path: Path) -> dict[int, str]:
    """The comment of each line of a module, escaped for a Markdown table."""
    tokens = tokenize.generate_tokens(io.StringIO(path.read_text("utf-8")).readline)
    return {
        token.start[0]: re.sub(r"([\\`*_<>|\[\]])", r"\\\1", token.string.lstrip("# "))
        for token in tokens
        if token.type == tokenize.COMMENT
    }


def described_columns(path: Path, node: ast.expr) -> list[tuple[str, str]]:
    """The name of each column of a list, with the comment on the line of the name.

    Args:
        path: The module of the list, read without importing it.
        node: A list of texts, of constants of schema.py and of other lists of the
            module with a star, or one of these elements. A list built from another
            one, such as `[f"empty_{column}" for column in ...]`, gives one name,
            `empty_<column>`.

    Raises:
        ValueError: The node has another form.
    """
    match node:
        case ast.List(elts=elements):
            return [pair for e in elements for pair in described_columns(path, e)]
        case ast.Constant(value=str(name)):
            return [(name, line_comments(path).get(node.lineno, ""))]
        case ast.Name(id=name):
            return described_columns(SCHEMA, assignments(SCHEMA)[name])
        case ast.Starred(value=ast.Name(id=name)):
            return described_columns(path, assignments(path)[name])
        case ast.ListComp(elt=ast.JoinedStr(values=parts)):
            name = "".join(
                part.value if isinstance(part, ast.Constant) else f"<{part.value.id}>"
                for part in parts
            )
            return [(name, line_comments(path).get(node.elt.lineno, ""))]
    raise ValueError(f"{path.name}, line {node.lineno}: not a column of a list")


def columns_table(list_name: str = "COLUMNS", required_name: str = "REQUIRED") -> str:
    """Markdown table of the columns of the events, from two lists of schema.py.

    Args:
        list_name: The list of the columns.
        required_name: The list of the columns that are never empty.
    """
    nodes = assignments(SCHEMA)
    required = ast.literal_eval(nodes[required_name])
    allowed = {
        key.value: ast.literal_eval(nodes[value.id])
        for key, value in zip(
            nodes["ALLOWED_VALUES"].keys, nodes["ALLOWED_VALUES"].values
        )
    }
    rows = ["| Column | Required | Allowed values | Description |", "|---|---|---|---|"]
    for name, description in described_columns(SCHEMA, nodes[list_name]):
        values = ", ".join(f"`{value}`" for value in allowed.get(name, []))
        rows.append(
            f"| `{name}` | {'yes' if name in required else 'no'} | {values} | {description} |"
        )
    return "\n".join(rows)


def described_table(path: Path, list_name: str) -> str:
    """Markdown table of the columns of a list of a module: name and description."""
    node = assignments(path)[list_name]
    rows = [f"| `{name}` | {text} |" for name, text in described_columns(path, node)]
    return "\n".join(["| Column | Description |", "|---|---|", *rows])


def european_states() -> str:
    """The states of the scope, by name, each one with its code."""
    codes = assignments(SCHEMA)["EUROPEAN_STATES"].args[0]
    names = sorted((country_name(code), code) for code in ast.literal_eval(codes))
    return ", ".join(f"{name} (`{code}`)" for name, code in names)


# Used by data-dictionary.md. The numbers of the sections on the context
# tables come from the constants of the sources.
_stanford = module_constants(
    SOURCE_DIR / "sources" / "stanford.py", "LAT_RANGE", "LON_RANGE", "RECHECK_DAYS"
)
_euvsdisinfo = module_constants(
    SOURCE_DIR / "sources" / "euvsdisinfo.py", "HEAD_DAYS", "FULL_INTERVAL"
)
_full_days = _euvsdisinfo["FULL_INTERVAL"]
_start = module_constants(SCHEMA, "SCOPE_START")["SCOPE_START"]
myst_substitutions = {
    "lat_range": number_range(_stanford["LAT_RANGE"]),
    "lon_range": number_range(_stanford["LON_RANGE"]),
    "recheck_days": _stanford["RECHECK_DAYS"],
    "start_day": f"{_start.day} {_start:%B %Y}",
    "head_days": _euvsdisinfo["HEAD_DAYS"],
    "full_interval": f"{_full_days} or {_full_days + 1} days",
    "columns_table": columns_table(),
    # The build refuses a published row with an empty cluster column. REQUIRED does
    # not name them: it is for the clean tables, which do not have them.
    "cluster_columns_table": columns_table("CLUSTER_COLUMNS", "CLUSTER_COLUMNS"),
    "sources_table": described_table(SCHEMA, "SOURCE_COLUMNS"),
    "quality_table": described_table(SOURCE_DIR / "pipeline" / "quality.py", "COLUMNS"),
    "european_states": european_states(),
    "schema_version": assignments(SCHEMA)["SCHEMA_VERSION"].value,
}


def drop_non_prose(
    app: Sphinx,
    pagename: str,
    templatename: str,
    context: dict[str, object],
    doctree: docutils_nodes.document | None,
) -> None:
    """Keep only the sentences of a page in the tree that the link preview reads.

    The preview extension builds the description of a page from the text of the
    tree, in the order of the page. Without this, the description of the front
    page starts with the alt text of the badges, the one of a module page ends
    with the names of its headings, and the one of a decision record starts with
    its status line. Sphinx has written the page body before this event, so the
    page itself does not change.

    Args:
        app: The Sphinx application, unused.
        pagename: The name of the page, unused.
        templatename: The template of the page, unused.
        context: The template context of the page, unused.
        doctree: The tree of the page, None for a page that has no source.
    """
    if doctree is None:
        return
    non_prose = (docutils_nodes.image, docutils_nodes.table, docutils_nodes.title)
    for node in list(doctree.findall(non_prose)):
        node.parent.remove(node)
    for paragraph in list(doctree.findall(docutils_nodes.paragraph)):
        if paragraph.astext().startswith("Status: "):
            paragraph.parent.remove(paragraph)


def setup(app: Sphinx) -> None:
    """Connect the description cleanup before the preview extension reads the tree.

    A lower priority number runs first; the extension uses the default, 500.
    """
    app.connect("html-page-context", drop_non_prose, priority=400)
