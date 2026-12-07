"""Sphinx configuration.

See https://www.sphinx-doc.org/en/master/usage/configuration.html
"""

import ast
import io
import os
import re
import tokenize
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[1] / "src" / "tracker" / "schema.py"

project = "Europe Hybrid Incidents Tracker"
author = "Samy Antoine SAAD"
copyright = f"2026, {author}"

extensions = [
    "autoapi.extension",
    "myst_parser",
    "sphinx.ext.napoleon",
    "sphinxcontrib.mermaid",
]
myst_enable_extensions = ["substitution"]
myst_heading_anchors = 3
myst_fence_as_directive = ["mermaid"]
# Pinned so that the diagrams render the same way at each build.
mermaid_version = "12.4.0"
# Mermaid 12 defaults to the ELK layout and the neo look for flowcharts; keep
# the Dagre layout and the classic look of Mermaid 11. The extension sets the
# theme. startOnLoad stays false: the extension starts the render itself.
# wrappingWidth stops Mermaid 12 from wrapping the labels that 11 kept on one line.
mermaid_init_config = {
    "startOnLoad": False,
    "layout": "dagre",
    "look": "classic",
    "flowchart": {"wrappingWidth": 1000},
}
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
# Set by Read the Docs; empty in local and CI builds.
html_baseurl = os.environ.get("READTHEDOCS_CANONICAL_URL", "")

# The French catalogues, as `docs/locale/fr/LC_MESSAGES/<page>.po`. Read the
# Docs builds the French project with `-D language=fr` and no other option.
locale_dirs = ["locale"]


def add_language_tag(app, config):
    """Add the tag `lang_<language>`, which selects the `only` blocks of a diagram."""
    app.tags.add(f"lang_{config.language}")


def setup(app):
    """Register the hook that adds the language tag."""
    app.connect("config-inited", add_language_tag)


def schema_nodes(source: str) -> dict[str, ast.expr]:
    """The top-level assignments of schema.py, read without importing it."""
    return {
        node.targets[0].id: node.value
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
    }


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


# Used by data-dictionary.md.
myst_substitutions = {
    "columns_table": columns_table(),
    "cluster_columns_table": columns_table("CLUSTER_COLUMNS"),
    "schema_version": schema_nodes(SCHEMA.read_text(encoding="utf-8"))[
        "SCHEMA_VERSION"
    ].value,
}
