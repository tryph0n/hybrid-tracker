"""The reader that the curation files of the sources share."""

import csv
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

from tracker.errors import UserError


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
