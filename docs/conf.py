"""Sphinx configuration.

See https://www.sphinx-doc.org/en/master/usage/configuration.html
"""

import ast
import datetime
import io
import os
import re
import tokenize
from pathlib import Path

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
]
myst_enable_extensions = ["linkify", "substitution"]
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

# AutoAPI parses the source without importing it: the docs need none of the
# app dependencies. Only the tracker package: the Streamlit page is a script.
autoapi_dirs = ["../src/tracker"]
autoapi_options = ["members", "undoc-members", "show-module-summary"]

html_theme = "furo"
html_title = project
html_static_path = ["_static"]
html_css_files = ["mermaid.css"]
# Set by Read the Docs; empty in local and CI builds.
html_baseurl = os.environ.get("READTHEDOCS_CANONICAL_URL", "")


def schema_nodes(source: str) -> dict[str, ast.expr]:
    """The top-level assignments of schema.py, read without importing it."""
    return {
        node.targets[0].id: node.value
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
    }


def module_constants(path: Path, *keys: str) -> dict[str, object]:
    """The named constants of a module, read without importing it.

    Reads a literal, a tuple of literals, `timedelta(days=N)` as the number N
    and `date(Y, M, D)` as a date.
    """
    nodes = schema_nodes(path.read_text("utf-8"))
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


def columns_table(list_name: str = "COLUMNS") -> str:
    """Markdown table of the columns of a list of schema.py, read without importing it."""
    source = SCHEMA.read_text(encoding="utf-8")
    nodes = schema_nodes(source)
    required = [element.value for element in nodes["REQUIRED"].elts]
    allowed = {
        key.value: [element.value for element in nodes[value.id].elts]
        for key, value in zip(
            nodes["ALLOWED_VALUES"].keys, nodes["ALLOWED_VALUES"].values
        )
    }
    # Each column is described by the comment on its line.
    comments = {
        token.start[0]: token.string.lstrip("# ")
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT
    }

    rows = ["| Column | Required | Allowed values | Description |", "|---|---|---|---|"]
    for element in nodes[list_name].elts:
        name = element.value
        values = ", ".join(f"`{value}`" for value in allowed.get(name, []))
        # Comments are plain text: escape what Markdown would interpret.
        description = re.sub(
            r"([\\`*_<>|\[\]])", r"\\\1", comments.get(element.lineno, "")
        )
        rows.append(
            f"| `{name}` | {'yes' if name in required else 'no'} | {values} | {description} |"
        )
    return "\n".join(rows)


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
    "cluster_columns_table": columns_table("CLUSTER_COLUMNS"),
    "schema_version": schema_nodes(SCHEMA.read_text(encoding="utf-8"))[
        "SCHEMA_VERSION"
    ].value,
}
