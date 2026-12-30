"""The reader that the curation files of the sources share."""

import csv
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

from tracker.errors import UserError
from tracker.paths import CURATION_DIR
from tracker.schema import EUROPEAN_STATES


class Line(NamedTuple):
    """One line of a curation file."""

    number: int
    """The line number in the file, from 1."""
    where: str
    """`<file> line <number>`, for a message."""
    cells: list[str]
    """The cells, as many as the columns of the header."""


def read_lines(path: Path, header: Sequence[str], what: str) -> Iterator[Line]:
    """Read the lines of a curation CSV file, after the header.

    Args:
        path: The CSV file, in UTF-8.
        header: The columns of the first line.
        what: What the file holds, for the message of a missing file.

    Yields:
        The lines, each with as many cells as `header`.

    Raises:
        UserError: The file is missing, its header is not `header`, or a line
            has another number of cells. The message names the file and, for a
            line, its number. The error of a missing file or of the header is
            raised when the first line is asked for.
    """
    try:
        handle = path.open(encoding="utf-8", newline="")
    except FileNotFoundError:
        raise UserError(f"{path.name} is missing ({what}).") from None
    with handle:
        reader = csv.reader(handle)
        if next(reader, None) != list(header):
            raise UserError(f"{path.name}: the header must be {','.join(header)}.")
        for row in reader:
            where = f"{path.name} line {reader.line_num}"
            if len(row) != len(header):
                raise UserError(f"{where}: {len(header)} columns are needed.")
            yield Line(reader.line_num, where, row)


PLACES_PATH = CURATION_DIR / "cyber_places.csv"
PLACES_HEADER = ["event_id", "code", "place", "reason"]
PLACE_SOURCES = frozenset(["cedb", "eurepoc"])
REGION_CODES = frozenset(["EUROPE", "EU", "NATO", "WESTEU", "NORTHEU", "BALKANS"])
"""The codes of an area that is not a state, as the EuRepoC dataset writes them."""


class Place(NamedTuple):
    """One line of `curation/cyber_places.csv`: the place of one cyber row."""

    code: str
    """A European state (`EUROPEAN_STATES`) or an area (`REGION_CODES`)."""
    place: str
    """The text for the column `place`."""
    where: str
    """`<file> line <number>`, for a message."""


def read_places(path: Path = PLACES_PATH) -> dict[str, Place]:
    """Read the places that a person gave to cyber rows with no target country.

    Args:
        path: The CSV file: the columns `event_id` (`cedb:<slug>` or
            `eurepoc:<id>`), `code`, `place` and `reason`.

    Returns:
        The lines by `event_id`.

    Raises:
        UserError: The file is missing, its header is not the expected one, or
            a line has an empty value, a source that is not in `PLACE_SOURCES`,
            a code that is neither in `EUROPEAN_STATES` nor in `REGION_CODES`,
            or an `event_id` that a line before it has. The message names the
            file and the line.
    """
    places: dict[str, Place] = {}
    for line in read_lines(path, PLACES_HEADER, "the list of places"):
        event_id, code, place, _reason = line.cells
        if not all(value.strip() for value in line.cells):
            raise UserError(f"{line.where}: each of the four values is needed.")
        source, _, native_id = event_id.partition(":")
        if source not in PLACE_SOURCES or not native_id:
            raise UserError(
                f"{line.where}: an event_id is `cedb:<slug>` or `eurepoc:<id>`."
            )
        if code not in EUROPEAN_STATES | REGION_CODES:
            raise UserError(f"{line.where}: unknown code {code!r}.")
        if event_id in places:
            raise UserError(f"{line.where}: the event {event_id} is repeated.")
        places[event_id] = Place(code, place, line.where)
    return places
