"""Draw the preview image of the static front page and write `src/static/preview.png`.

A shared link shows this image (`og:image`), and so do the pages that embed it by
its address. It is often seen about 400 pixels wide, so it has one idea and no
other words than the name of the site, beside the points of its map. Each letter
is large enough to read at that width, and nothing stands within `MARGIN` of an edge,
because some services crop the image.

- The points come from the NonCommercial dataset at the pinned revision
  `REVISION`, which has every kind of incident, chosen and counted by the code of
  the site. So the image is under CC BY-NC 4.0 (`src/static/NOTICE.txt`).
- An incident with coordinates is at its place, as on the map of the site: a
  larger point is a place with more incidents. Nearly all are drone incidents,
  because only one source gives coordinates.
- The other incidents have only a country. Each country has one point for each
  domain of them, larger for more incidents. Such a point gives the country and
  the kind of incident, not a place. Its centre is always inside the country, as
  near to the middle as the other country points allow; in a small country its
  edge crosses the border, in the smallest ones most of the point is outside, and
  points of the same country can overlap. A point with no room is left out with a
  warning. An incident of several countries counts in each of them.
- The country points have a smaller scale than the places (`COUNTRY_SCALE`), so that
  the small countries hold theirs. Every one has room at the pinned revision.
- Each point has the colour of its domain. The country points are over the places,
  and the places go from the most common domain to the rarest, so that "Air",
  the domain of nearly every place, does not cover the other domains.
- The image has no key, no count and no date: a count would soon be wrong.
- The file keeps every colour: a palette of 256 changes those of the rare domains.
- The land is the country file of the countries map (Natural Earth, public domain)
  in the projection of that map. The file holds only the European states of the
  data, so the image draws no sea: the empty area is a sea or a state that the
  data does not cover. The file lacks the north of Cyprus, so the script reads it
  from the source of the file and draws the island whole, with no line inside.
  The tiles of the points map are not used, because OpenStreetMap asks for a
  credit in the image.
- Some data is not drawn. A place outside the frame of the countries map has no
  land here: the Canary Islands. The places on Cyprus would cover the whole island
  at this scale, so it has only its country points. A place that touches no land
  of the file would seem to stand in the sea: Melilla, on the coast of Africa. An
  incident with no coordinates and no country has no point, and Ukraine and the
  United States have none because the file has no shape for them.
- The colours come from the light theme (`theme_colours`) and the letters from the
  font of the app. The background is the band at the top of the site, the land is
  the page. A link shows one fixed image, which cannot follow the theme of the
  reader, so the image has the light theme only.

The same revision gives the same image. To show newer data, set `REVISION` to the
commit of a newer tag of the dataset, and change the version and the counts of
what is not drawn in the entry of `src/static/NOTICE.txt`.

Run it from the root of the repository with
`uv run --with fonttools==4.62.1 python scripts/make_preview.py`. It downloads the
events from Hugging Face and the shapes of Natural Earth from GitHub, with no account.
Pillow is in the `dev` group and brotli in the `pipeline` group of
`pyproject.toml`; the lock has no fonttools.
The script writes only the image. The address of the image in the pages has a hash
of the file, so a new image gets a new address by itself.
"""

import io
import json
import logging
from collections import Counter
from collections.abc import Callable
from itertools import pairwise
from typing import Any

import numpy as np
import pandas as pd
from cut_country_map import DECIMALS, SOURCE_URL, inside, ring_box
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from huggingface_hub import hf_hub_download
from PIL import Image, ImageChops, ImageDraw, ImageFont

from tracker import clock, http
from tracker.display.charts import marker_size, project
from tracker.display.country_map import CODE_FIELD, read_table
from tracker.display.design import page_theme, theme_colours
from tracker.display.site import PREVIEW_SIZE, PREVIEW_SOURCE
from tracker.display.texts import SITE_NAME
from tracker.display.views import (
    Shown,
    count_by_country_domain,
    default_filters,
    has_point,
    places,
    prepare_events,
    published_sources,
    registry_tables,
)
from tracker.layout import EVENTS_FILE
from tracker.paths import APP_FONT, STATIC_DIR
from tracker.sources import DATASETS, SOURCES

logger = logging.getLogger(__name__)

REVISION = "1d52fd7ae7f25830099134c51133bee3385a8bbd"
"""The commit of the tag v2.13.1 of the NonCommercial dataset."""

OVERSAMPLING = 4
"""The image is drawn this many times larger, then reduced, so that its lines are smooth."""

MARGIN = 60
TITLE_SIZE = 132
TITLE_WEIGHT = 700

RING = 0.8
"""The width of the ring in the land colour that separates two points that touch."""

COUNTRY_SCALE = 0.8
"""The size of a country point against a place with the same number of incidents."""

COUNTRY_GAP = 1.5
"""The space between two country points, in pixels."""

BORDER = 1.2

HIDDEN_BY_ITS_POINTS = "CY"
"""The state in whose box no place is drawn: at this scale one point covers the whole island."""

NORTH_OF_CYPRUS = "CYN"
"""The code (`ADM0_A3`) of the north of Cyprus in Natural Earth, which gives it as a shape apart."""

Point = tuple[float, float]
Mark = tuple[Point, float, str]
"""The centre, the radius and the colour of a point."""

Ring = list[Point]


def load_font(weight: int, size: int) -> ImageFont.FreeTypeFont:
    """The font of the app at one weight, as a font that Pillow can draw."""
    font = instantiateVariableFont(TTFont(APP_FONT), {"wght": weight})
    data = io.BytesIO()
    font.flavor = None
    font.save(data)
    data.seek(0)
    return ImageFont.truetype(data, size * OVERSAMPLING)


def land_rings() -> dict[str, list[Ring]]:
    """The outline of each part of a state in the frame of the countries map, by the code of the state."""
    table = read_table()
    shapes = json.loads((STATIC_DIR / table["file"]).read_text(encoding="utf-8"))
    return {
        feature["properties"][CODE_FIELD]: [
            [(lon, lat) for lon, lat in polygon[0]]
            for polygon in feature["geometry"]["coordinates"]
            if inside(ring_box(polygon[0]), table["ranges"])
        ]
        for feature in shapes["features"]
    }


def north_of_cyprus(source: list[dict[str, Any]]) -> Ring:
    """The outline of the north of Cyprus from the source of the country file, rounded like that file."""
    [shape] = [
        feature["geometry"]["coordinates"][0]
        for feature in source
        if feature["properties"]["ADM0_A3"] == NORTH_OF_CYPRUS
    ]
    return [(round(lon, DECIMALS), round(lat, DECIMALS)) for lon, lat in shape]


def sides(ring: Ring) -> set[frozenset[Point]]:
    """The sides of a closed ring, each one the same in both directions."""
    return {frozenset(side) for side in pairwise(ring) if side[0] != side[1]}


def read_incidents() -> Shown:
    """The incidents that the front page of the site shows at the pinned revision."""
    path = hf_hub_download(
        DATASETS["nc"], EVENTS_FILE, repo_type="dataset", revision=REVISION
    )
    events = prepare_events(pd.read_parquet(path))
    listed = published_sources(events, list(SOURCES))
    shown = registry_tables(
        events, clock.utc_today(), default_filters(listed), listed
    ).shown
    assert shown is not None
    return shown


def place_marks(shown: Shown) -> list[Mark]:
    """The points of the places that the image can show, projected, in drawing order."""
    table, colours = read_table(), page_theme(False).colors
    found = [
        place
        for place in places(
            shown.lines[has_point(shown.lines)], shown.in_domain, list(colours)
        )
        for box in [(place.lon, place.lat, place.lon, place.lat)]
        if inside(box, table["ranges"])
        and not inside(box, table["boxes"][HIDDEN_BY_ITS_POINTS])
    ]
    total = Counter[str]()
    for place in found:
        total.update(place.domain_counts)
    return [
        (project(place.lon, place.lat), marker_size(count) / 2, colours[domain])
        for domain, _ in total.most_common()
        for place in found
        if (count := place.domain_counts.get(domain))
    ]


def country_counts(shown: Shown) -> dict[str, list[tuple[str, int]]]:
    """The incidents with no coordinates of each state in each domain, the most common domain first."""
    located = shown.lines.loc[has_point(shown.lines), "cluster_id"]
    rows = shown.rows[~shown.rows["cluster_id"].isin(located)]
    counts = count_by_country_domain(rows).sort_values(
        ["events", "domain"], ascending=[False, True]
    )
    found: dict[str, list[tuple[str, int]]] = {}
    for code, domain, count in counts.itertuples(index=False):
        found.setdefault(code, []).append((domain, count))
    return found


def extremes(marks: list[tuple[Point, float]]) -> list[tuple[Point, float]]:
    """The marks of one radius that decide the size of the map: the last one in each direction."""
    return [
        choose(marks, key=lambda mark: mark[0][axis])
        for choose in (min, max)
        for axis in (0, 1)
    ]


def fit(marks: list[tuple[Point, float]]) -> Callable[[Point], Point]:
    """The largest map whose marks all stay inside the margins, against the right one.

    Args:
        marks: Projected points, each with the radius of its mark in pixels.

    Returns:
        The function from a projected point to its pixel in the oversampled image.
    """
    width, height = PREVIEW_SIZE
    scale = min(
        (height - 2 * MARGIN - above - below) / (north - south)
        for (_, north), above in marks
        for (_, south), below in marks
        if north > south
    )
    left = min(width - MARGIN - radius - x * scale for (x, _), radius in marks)
    top = max(MARGIN + radius + y * scale for (_, y), radius in marks)

    def pixel(point: Point) -> Point:
        x, y = point
        return (left + x * scale) * OVERSAMPLING, (top - y * scale) * OVERSAMPLING

    return pixel


def touches(land: Image.Image, centre: Point, radius: float) -> bool:
    """Whether the disc of a point covers a part of the land."""
    disc = Image.new("L", land.size)
    ImageDraw.Draw(disc).circle(centre, radius, fill=1)
    return ImageChops.multiply(disc, land).getbbox() is not None


def put(
    state: Image.Image,
    centre: Point,
    radius: float,
    own: list[Mark],
    others: list[Mark],
) -> Point | None:
    """Choose the position of a country point. Every length is in pixels of the oversampled image.

    Args:
        state: The mask of the country.
        centre: The centre of the country.
        radius: The radius of the point.
        own: The points of the country that are already there, none smaller than the new one.
        others: The points of the other countries that are already there.

    Returns:
        The free position in the country that is the nearest to its centre, with
        the whole point in the country if possible. When no position is free, the
        one that covers the least of the points in `own`, each of which stays in
        sight. None when a point would hide another or touch one in `others`.
    """
    box = state.getbbox()
    if box is None:
        return None
    pad = round(radius) + 1
    corner = np.array([box[0] - pad, box[1] - pad])
    near = state.crop((*corner.tolist(), box[2] + pad, box[3] + pad))
    whole = near
    for angle in np.linspace(0, 2 * np.pi, 16, endpoint=False):
        shift = round(radius * np.cos(angle)), round(radius * np.sin(angle))
        whole = ImageChops.darker(whole, ImageChops.offset(near, *shift))
    rows, columns = np.nonzero(np.asarray(near))
    spots = np.column_stack([columns, rows]) + corner
    is_whole = np.asarray(whole)[rows, columns] > 0

    def distance(point: Point) -> np.ndarray:
        return np.asarray(np.hypot(*(spots - point).T))

    def space(marks: list[Mark]) -> np.ndarray:
        """The space from the new point to the nearest of `marks`, below 0 where it covers one."""
        gaps = [distance(point) - other - radius for point, other, _ in marks]
        return np.min([np.full(len(spots), np.inf), *gaps], axis=0)

    edge = MARGIN * OVERSAMPLING + radius
    allowed = ((spots >= edge) & (spots <= np.array(state.size) - edge)).all(axis=1)
    allowed &= space(others) >= COUNTRY_GAP * OVERSAMPLING
    free = allowed & (space(own) >= COUNTRY_GAP * OVERSAMPLING)
    for area in (free & is_whole, free):
        if area.any():
            best = np.where(area, distance(centre), np.inf).argmin()
            return float(spots[best][0]), float(spots[best][1])
    for point, _, _ in own:
        allowed &= distance(point) >= radius
    if not allowed.any():
        return None
    best = np.where(allowed, space(own), -np.inf).argmax()
    return float(spots[best][0]), float(spots[best][1])


def country_marks(
    counts: dict[str, list[tuple[str, int]]],
    shapes: dict[str, Image.Image],
    centres: dict[str, Point],
) -> list[Mark]:
    """The country points, in pixels of the oversampled image and in drawing order.

    The most common domain of each country is placed first, then the second one of
    each country, and so on, so that no country takes the room of its neighbour.

    Args:
        counts: The incidents of each state in each domain, the most common domain first.
        shapes: The mask of each state.
        centres: The centre of each state.
    """
    colours = page_theme(False).colors
    marks: dict[str, list[Mark]] = {code: [] for code in counts.keys() & shapes.keys()}
    queue = sorted(
        (rank, shapes[code].histogram()[255], code)
        for code in marks
        for rank in range(len(counts[code]))
    )
    for rank, _, code in queue:
        domain, count = counts[code][rank]
        radius = marker_size(count) / 2 * COUNTRY_SCALE * OVERSAMPLING
        others = [mark for c, found in marks.items() if c != code for mark in found]
        centre = put(shapes[code], centres[code], radius, marks[code], others)
        if centre is None:
            logger.warning("No room for the point of %s, %s (%d)", code, domain, count)
            continue
        if not shapes[code].getpixel((int(centre[0]), int(centre[1]))):
            raise ValueError(f"The point of {code}, {domain} is outside its country.")
        marks[code].append((centre, radius, colours[domain]))
    return [mark for code in sorted(marks) for mark in marks[code]]


def draw_map(image: Image.Image) -> None:
    """Draw the land and the points at the right of the image, as large as the margins allow."""
    colours = theme_colours(False)
    source = http.get_json(SOURCE_URL)["features"]
    states, north = land_rings(), north_of_cyprus(source)
    rings = [ring for parts in states.values() for ring in parts]
    shown = read_incidents()
    marks = place_marks(shown)
    coast = [
        (project(*point), BORDER / 2) for ring in [*rings, north] for point in ring
    ]
    pixel = fit(extremes(coast) + [(point, size) for point, size, _ in marks])

    draw = ImageDraw.Draw(image)
    land = Image.new("L", image.size)
    shapes = {}
    for code, parts in states.items():
        shape = Image.new("L", image.size)
        for ring in [*parts, north] if code == HIDDEN_BY_ITS_POINTS else parts:
            ImageDraw.Draw(shape).polygon(
                [pixel(project(*point)) for point in ring], fill=255
            )
        land = ImageChops.lighter(land, shape)
        shapes[code] = shape
    image.paste(colours.page, mask=land)
    borders = set().union(*map(sides, rings)) ^ sides(north)
    for side in borders:
        draw.line(
            [pixel(project(*point)) for point in side],
            fill=colours.border,
            width=round(BORDER * OVERSAMPLING),
        )

    centres = {}
    for feature in source:
        about = feature["properties"]
        centres[about[CODE_FIELD]] = pixel(project(about["LABEL_X"], about["LABEL_Y"]))
    on_land = [
        (centre, size * OVERSAMPLING, colour)
        for point, size, colour in marks
        if touches(land, centre := pixel(point), size * OVERSAMPLING)
    ]
    on_countries = country_marks(country_counts(shown), shapes, centres)
    for centre, radius, colour in on_land + on_countries:
        draw.circle(centre, radius + RING * OVERSAMPLING, fill=colours.page)
        draw.circle(centre, radius, fill=colour)


def draw_title(draw: ImageDraw.ImageDraw) -> None:
    """Draw the name of the site, one word on each line, from the top margin to the bottom one."""
    font = load_font(TITLE_WEIGHT, TITLE_SIZE)
    words = SITE_NAME.split()
    first = MARGIN * OVERSAMPLING - font.getbbox(words[0], anchor="ls")[1]
    last = (PREVIEW_SIZE[1] - MARGIN) * OVERSAMPLING
    last -= font.getbbox(words[-1], anchor="ls")[3]
    for row, word in enumerate(words):
        baseline = first + (last - first) * row / (len(words) - 1)
        draw.text(
            (MARGIN * OVERSAMPLING, baseline),
            word,
            font=font,
            fill=theme_colours(False).text,
            anchor="ls",
        )


def draw_preview() -> Image.Image:
    """The preview image, at its final size."""
    width, height = PREVIEW_SIZE
    image = Image.new(
        "RGB",
        (width * OVERSAMPLING, height * OVERSAMPLING),
        theme_colours(False).sidebar,
    )
    draw_map(image)
    draw_title(ImageDraw.Draw(image))
    return image.resize(PREVIEW_SIZE, Image.Resampling.LANCZOS)


def main() -> None:
    """Write the preview image."""
    logging.basicConfig()
    draw_preview().save(PREVIEW_SOURCE, optimize=True)


if __name__ == "__main__":
    main()
