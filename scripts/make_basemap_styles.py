"""Make the basemap style files of the points map.

The map draws vector tiles. The styles of the tiles server write the name of each
place in two scripts (for example "Bulgaria България"), so the app serves its own
copy of each style, changed so that each name label reads the name in the language
of the page. The script downloads the `bright` style (light theme) and the `dark`
style (dark theme), and for each language of the page it writes:

- `src/static/basemap-<theme>-<language>-<hash>.json`: the changed style, as
  compact JSON, where `<hash>` is the first 12 hex digits of the SHA-256 of its
  content, so a new style never comes from an old copy in a browser. The script
  removes the other style files of the folder.
- `src/static/licences/`: the licence files of the two styles and of the changes
  of the tiles server, at the pinned commit of the styles repository.
- `src/static/NOTICE.txt`: the source, the date of the copy, the change and the
  licences of the style files. The script writes only its own entry of this file.
- `src/tracker/reference/basemap.json`: the name of each style file, by theme and
  language.

The changes, in each style:

- each `text-field` that reads a name becomes `coalesce(name:<language>,
  name:latin, name)`. The labels of the road numbers read `ref` and stay;
- the `icon-image` that names the icon `circle-11` is removed: the icon file holds
  `circle_11`, so the browser asked a CDN for the icon and got a 404;
- the source `ne2_shaded`, which no layer uses, is removed.

The script stops with an error and changes no file when a download fails, when a
style has no name label, when a text field reads neither a name nor `ref`, or when
a layer uses `ne2_shaded`.

A person runs the script and reviews what it writes: a new style can break the
contrast of the group numbers, or change the addresses of the fonts and the icons.
The app still needs the server for the tiles. When the server fails, the map shows
the points, the group numbers and the legend on a plain colour, with no land, border
or name; when it is slow, the points wait for it.

To use another provider, change `STYLE_URL`, `STYLE_OF_THEME`, the licence addresses
and the text of `notice_entry` here, the module `tracker.display.basemap`, and the
text of `tracker.display.privacy`, which says what the provider receives from a
visitor. When its tiles do not follow the OpenMapTiles schema (`name:<language>`,
`name:latin`), change `name_expression` and `label_kind` too.

Usage (from the repository root):
    uv run python scripts/make_basemap_styles.py
"""

import copy
import datetime
import json
import logging
from pathlib import Path
from typing import Any

from tracker import http
from tracker.display.basemap_files import FILE_PREFIX, TABLE_PATH, THEMES
from tracker.display.i18n import LANGUAGES
from tracker.display.static_files import hashed_name, serialize, write_static
from tracker.paths import STATIC_DIR

logger = logging.getLogger(__name__)

LICENCE_DIR = "licences"

STYLE_URL = "https://tiles.openfreemap.org/styles/{style}"
STYLE_OF_THEME = {"light": "bright", "dark": "dark"}
STYLES_COMMIT = "006ea5796803ba2df4330888836cb0a8f17473b4"
LICENCE_URL = (
    "https://raw.githubusercontent.com/hyperknot/openfreemap-styles/"
    f"{STYLES_COMMIT}/{{path}}"
)
LICENCE_PATHS = {
    "bright.txt": "styles/bright/LICENSE.md",
    "dark.txt": "styles/dark/LICENSE.md",
    "openfreemap-changes.txt": "LICENSE.md",
}

UNUSED_SOURCE = "ne2_shaded"
BAD_ICON = "circle-11"


def name_expression(language: str) -> list[Any]:
    """The text of a name label: the language, then the Latin name, then the local one."""
    return [
        "coalesce",
        ["get", f"name:{language}"],
        ["get", "name:latin"],
        ["get", "name"],
    ]


def label_kind(text_field: Any) -> str:
    """Tell what a `text-field` reads: `name`, `ref` (road numbers) or `other`."""
    text = json.dumps(text_field)
    if '"name' in text or "{name" in text:
        return "name"
    if '"ref"' in text or "{ref}" in text:
        return "ref"
    return "other"


def localize(style: dict[str, Any], language: str, what: str) -> dict[str, Any]:
    """The style with its name labels in `language`.

    Args:
        style: A style of the tiles server. It is not changed.
        language: A code of `LANGUAGES`.
        what: The name of the style, for the error messages.

    Returns:
        The changed copy of the style.

    Raises:
        ValueError: When a layer reads the removed source, when a text field reads
            neither a name nor `ref`, or when the style has no name label.
    """
    result = copy.deepcopy(style)
    names = 0
    for layer in result["layers"]:
        if layer.get("source") == UNUSED_SOURCE:
            raise ValueError(f"{what}: layer {layer['id']} reads {UNUSED_SOURCE}")
        layout = layer.get("layout", {})
        if "text-field" in layout:
            kind = label_kind(layout["text-field"])
            if kind == "other":
                raise ValueError(
                    f"{what}: layer {layer['id']} has a text-field that reads "
                    "neither a name nor ref"
                )
            if kind == "name":
                layout["text-field"] = name_expression(language)
                names += 1
        if BAD_ICON in json.dumps(layout.get("icon-image")):
            del layout["icon-image"]
    if not names:
        raise ValueError(f"{what}: no name label")
    result["sources"].pop(UNUSED_SOURCE, None)
    return result


def notice_entry(names: list[str], copied: str) -> str:
    """The entry of the style files in `NOTICE.txt`."""
    files = ",\n".join(names)
    return (
        f"{files}:\n"
        "the bright (light theme) and dark (dark theme) vector map styles of "
        "OpenFreeMap, changed.\n"
        f"Source: {STYLE_URL.format(style='bright')} and "
        f"{STYLE_URL.format(style='dark')}\n"
        f"Copied: {copied}\n"
        "Change: each name label reads the name in the language of the file, then "
        "the Latin name, then the local name; the icon circle-11, which the icon "
        "file does not hold, is removed from the layers that ask for it; the "
        "unused source ne2_shaded is removed.\n"
        "Licence: the code of the styles is BSD 3-Clause (copies: "
        f"{LICENCE_DIR}/bright.txt, {LICENCE_DIR}/dark.txt); their design is "
        "CC BY 4.0, modified as described above; the changes of OpenFreeMap to "
        f"them are MIT ({LICENCE_DIR}/openfreemap-changes.txt).\n"
        "Made again with: uv run python scripts/make_basemap_styles.py\n"
    )


def write_files(
    styles: dict[str, dict[str, Any]],
    licences: dict[str, bytes],
    static_dir: Path,
    table_path: Path,
    copied: str,
) -> dict[str, dict[str, str]]:
    """Write the style files, the licence copies, the notice and the table.

    Every file is made in memory first, so an error changes no file.

    Args:
        styles: The downloaded style of each theme of `THEMES`.
        licences: The bytes of each licence file, by file name.
        static_dir: The folder of the static files.
        table_path: The table file.
        copied: The date of the copy, as `YYYY-MM-DD`.

    Returns:
        The name of the style file for each theme and each language.

    Raises:
        ValueError: When a style cannot be changed (see `localize`), or when the
            notice holds more than one entry of the style files.
    """
    contents: dict[str, bytes] = {}
    table: dict[str, dict[str, str]] = {}
    for theme in THEMES:
        table[theme] = {}
        for language in LANGUAGES:
            style = localize(styles[theme], language, f"{theme} style")
            content = serialize(style) + b"\n"
            name = hashed_name(content, f"{FILE_PREFIX}{theme}-{language}-", ".json")
            contents[name] = content
            table[theme][language] = name
    files = contents | {
        f"{LICENCE_DIR}/{name}": licence for name, licence in licences.items()
    }
    write_static(
        static_dir,
        FILE_PREFIX,
        ".json",
        files,
        notice_entry(sorted(contents), copied),
        table_path,
        {"files": table},
    )
    return table


def main() -> None:
    """Download the styles and the licences and write the files."""
    logging.basicConfig(level=logging.INFO)
    styles = {
        theme: http.get_json(STYLE_URL.format(style=STYLE_OF_THEME[theme]))
        for theme in THEMES
    }
    licences = {
        name: http.get(LICENCE_URL.format(path=path)).content
        for name, path in LICENCE_PATHS.items()
    }
    table = write_files(
        styles,
        licences,
        STATIC_DIR,
        TABLE_PATH,
        datetime.datetime.now(datetime.UTC).date().isoformat(),
    )
    logger.info("wrote %s", table)


if __name__ == "__main__":
    main()
