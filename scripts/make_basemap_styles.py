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

The dark style has more changes, so that the lines stay readable under the cells
of the GNSS layer (at night, areas are dark and only fine lines are bright; IHO
S-52, section 2.1.1):

- the two layers of the country borders, which are dark lines at `hsl(0,0%,23%)`,
  become five layers, from bottom to top: the sea border (dashed), a dark edge
  under the land borders, the country border, the disputed border (dashed), and,
  under all of them, the new `coastline` layer, drawn from the edge of the areas
  `water` of class `ocean`; from zoom 6 to zoom 7 a copy of it, `coastline_z6`,
  reads a second source of the same tiles that stops at zoom 5 (see
  `night_lines`). The filters of the country border and of the disputed
  border are those of the layers `boundary_2` and `boundary_disputed` of the light
  style, so that the map draws no solid border where a country is claimed or
  disputed. The region borders (`boundary_state`) stay under them;
- the text colour of the country names is `#C3C7CE`, that of the other place names
  `#9A9FA8`, and each has a dark halo of 1.4 px.

The script stops with an error and changes no file when a download fails, when a
style has no name label, when a text field reads neither a name nor `ref`, when a
layer uses `ne2_shaded`, or when the dark style lacks a layer that it changes (the
two country border layers, a place name layer, or the source `openmaptiles`) or
already has the layer `coastline`.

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

COUNTRY_BORDER_LAYERS = ("boundary_country_z0-4", "boundary_country_z5-")
"""The layers of the dark style that the lines of the dark map replace."""

PLACE_LAYERS = (
    "place_other",
    "place_suburb",
    "place_village",
    "place_town",
    "place_city",
    "place_city_large",
    "place_state",
    "place_country_other",
    "place_country_minor",
    "place_country_major",
)
"""The layers of the place names of the dark style. Those that start with
`place_country` are the country names."""

COAST_ID = "coastline"
"""The id of the new coastline layer."""

COAST_COPY_ID = "coastline_z6"
"""The id of the copy of the coastline that draws it from zoom 6 to zoom 7."""

COAST_SOURCE = "openmaptiles_coast"
"""The id of the tiles source of the copy: the same tiles, read up to zoom 5."""

COAST_COPY_MINZOOM = 6
COAST_COPY_MAXZOOM = 7
COAST_SOURCE_MAXZOOM = 5

TILE_SOURCE = "openmaptiles"

COAST_COLOUR = "#8A9099"
SEA_BORDER_COLOUR = "#4A4E56"
EDGE_COLOUR = "#0C0C0C"
BORDER_COLOUR = "#CDD1D8"
COUNTRY_NAME_COLOUR = "#C3C7CE"
PLACE_NAME_COLOUR = "#9A9FA8"
HALO_COLOUR = "rgba(12, 12, 12, 0.85)"
HALO_WIDTH = 1.4

COAST_WIDTH = ["interpolate", ["linear"], ["zoom"], 2, 0.6, 5, 0.8, 8, 1.2]
EDGE_WIDTH = ["interpolate", ["linear"], ["zoom"], 2, 2, 5, 2.8, 8, 3.8]
BORDER_WIDTH = ["interpolate", ["linear"], ["zoom"], 2, 0.9, 5, 1.3, 8, 2]

OCEAN = ["==", ["get", "class"], "ocean"]
COUNTRY_LEVEL = ["==", ["get", "admin_level"], 2]
AT_SEA = ["==", ["get", "maritime"], 1]
NOT_AT_SEA = ["!=", ["get", "maritime"], 1]
DISPUTED = ["==", ["get", "disputed"], 1]
NOT_DISPUTED = ["!=", ["get", "disputed"], 1]
NOT_CLAIMED = ["!", ["has", "claimed_by"]]
COUNTRY_FILTER = ["all", COUNTRY_LEVEL, NOT_AT_SEA, NOT_DISPUTED, NOT_CLAIMED]
DISPUTED_FILTER = ["all", NOT_AT_SEA, DISPUTED]
"""The filters of `boundary_2` and `boundary_disputed` of the light style."""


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


def line_layer(
    layer_id: str,
    source_layer: str,
    filter_: list[Any],
    paint: dict[str, Any],
    rounded: bool = True,
) -> dict[str, Any]:
    """A line layer of the tiles source."""
    layer: dict[str, Any] = {
        "id": layer_id,
        "type": "line",
        "source": TILE_SOURCE,
        "source-layer": source_layer,
        "filter": filter_,
        "paint": paint,
    }
    if rounded:
        layer["layout"] = {"line-cap": "round", "line-join": "round"}
    return layer


def night_lines(style: dict[str, Any], what: str) -> dict[str, Any]:
    """The dark style with bright fine lines and clear place names.

    The tiles of zoom 6 hold, in some places, an edge of the `ocean` areas that is
    no coast: it cuts the open sea in a straight line (Black Sea off Odesa at lon
    30.94, lat 45.09 to 46.58; Bay of Biscay at lon -2.81, lat 43.43 to 45.09;
    Atlantic off Morocco at lat 34.31, lon -8.44 to -6.65; near the North Cape at
    lon 25.31, lat 70.3 to 70.6), and a reader can take it for a sea border. The
    tiles of zoom 7 and of zoom 5 and under have no such edge. So from zoom 6 to
    zoom 7 a copy of the coastline, `coastline_z6`, reads a second source of the
    same tiles that stops at zoom 5, where the map then enlarges the zoom 5 tiles
    (a coast a little coarser), and `coastline` is hidden in that range. Remove
    both when the tiles of zoom 6 no longer have the edges.

    Args:
        style: The dark style, after `localize`. It is not changed.
        what: The name of the style, for the error messages.

    Returns:
        The changed copy of the style.

    Raises:
        ValueError: When the style lacks a layer that is changed or the source of
            the tiles, or already has the layer `coastline`.
    """
    result = copy.deepcopy(style)
    layers = result["layers"]
    ids = [layer["id"] for layer in layers]
    missing = [
        name for name in (*COUNTRY_BORDER_LAYERS, *PLACE_LAYERS) if name not in ids
    ]
    if missing:
        raise ValueError(f"{what}: no layer {', '.join(missing)}")
    if COAST_ID in ids:
        raise ValueError(f"{what}: the layer {COAST_ID} exists already")
    if TILE_SOURCE not in result["sources"]:
        raise ValueError(f"{what}: no source {TILE_SOURCE}")
    countries = [layer for layer in layers if layer["id"].startswith("place_country")]
    others = [
        layer
        for layer in layers
        if layer["id"] in PLACE_LAYERS and layer not in countries
    ]
    result["sources"][COAST_SOURCE] = {
        **result["sources"][TILE_SOURCE],
        "maxzoom": COAST_SOURCE_MAXZOOM,
    }

    lines = [
        line_layer(
            COAST_ID,
            "water",
            OCEAN,
            {
                "line-color": COAST_COLOUR,
                "line-width": COAST_WIDTH,
                "line-opacity": [
                    "step",
                    ["zoom"],
                    1,
                    COAST_COPY_MINZOOM,
                    0,
                    COAST_COPY_MAXZOOM,
                    1,
                ],
            },
        ),
        {
            **line_layer(
                COAST_COPY_ID,
                "water",
                OCEAN,
                {"line-color": COAST_COLOUR, "line-width": COAST_WIDTH},
            ),
            "source": COAST_SOURCE,
            "minzoom": COAST_COPY_MINZOOM,
            "maxzoom": COAST_COPY_MAXZOOM,
        },
        line_layer(
            "boundary_maritime",
            "boundary",
            ["all", COUNTRY_LEVEL, AT_SEA],
            {
                "line-color": SEA_BORDER_COLOUR,
                "line-width": 0.8,
                "line-dasharray": [3, 3],
            },
            rounded=False,
        ),
        line_layer(
            "boundary_edge",
            "boundary",
            ["any", COUNTRY_FILTER, DISPUTED_FILTER],
            {
                "line-color": EDGE_COLOUR,
                "line-opacity": 0.85,
                "line-width": EDGE_WIDTH,
            },
        ),
        line_layer(
            "boundary_country",
            "boundary",
            COUNTRY_FILTER,
            {"line-color": BORDER_COLOUR, "line-width": BORDER_WIDTH},
        ),
        line_layer(
            "boundary_disputed",
            "boundary",
            DISPUTED_FILTER,
            {
                "line-color": BORDER_COLOUR,
                "line-width": BORDER_WIDTH,
                "line-dasharray": [1, 2],
            },
            rounded=False,
        ),
    ]
    first = ids.index(COUNTRY_BORDER_LAYERS[0])
    layers[:] = [layer for layer in layers if layer["id"] not in COUNTRY_BORDER_LAYERS]
    layers[first:first] = lines

    for group, colour in (
        (countries, COUNTRY_NAME_COLOUR),
        (others, PLACE_NAME_COLOUR),
    ):
        for layer in group:
            layer.setdefault("paint", {}).update(
                {
                    "text-color": colour,
                    "text-halo-color": HALO_COLOUR,
                    "text-halo-width": HALO_WIDTH,
                    "text-halo-blur": 0,
                }
            )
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
        "unused source ne2_shaded is removed. In the dark files only: the country "
        "borders are bright lines (a sea border, a dark edge, a country border and "
        "a disputed border, with the filters of the light style), a coastline "
        "layer is added with a copy of it for zoom 6 to 7, and the place names "
        "have new colours and a dark halo.\n"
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
            if theme == "dark":
                style = night_lines(style, f"{theme} style")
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
