"""Write the population of the states of the European list for one year.

The script reads the World Bank indicator `SP.POP.TOTL` ("Population, total",
midyear estimates) and writes `src/tracker/reference/population.json`: the
reference year, the `lastupdated` date of the answer and one value for each state.
The file is checked in and made again by hand about once a year, because the
values are yearly.

- The answer mixes aggregates (World, income groups) with the countries. The
  script keeps the rows whose two-letter code (`country.id`) is in
  `EUROPEAN_STATES`.
- The Holy See (`VA`) is the only state of the list that the World Bank does not
  cover: it gets no value. Any other state that is missing stops the script.
- The reference year is the smallest of the latest non-empty years of the states
  (`mrnev=1`), so that all rates use one year. A state with no value in that year
  stops the script.
- Each call asks `per_page=400` and stops the script when the answer has more
  than one page, because a missing page would drop countries with no error.

Usage (from the repository root):
    uv run python scripts/fetch_population.py
"""

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tracker import http
from tracker.errors import UserError
from tracker.reference.population import PATH
from tracker.schema import EUROPEAN_STATES

logger = logging.getLogger(__name__)

URL = "https://api.worldbank.org/v2/country/all/indicator/SP.POP.TOTL"
UNCOVERED = frozenset({"VA"})
"""States of the list that the World Bank does not cover."""


def answer_url(query: str) -> str:
    """The URL of one call, with the JSON format and one page of 400 rows."""
    return f"{URL}?format=json&{query}&per_page=400"


def read_rows(answer: Any, what: str) -> tuple[str, list[dict[str, Any]]]:
    """The `lastupdated` date and the rows of an answer of one page.

    Raises:
        UserError: The answer has more than one page.
    """
    header, rows = answer
    if header["pages"] != 1:
        raise UserError(
            f"World Bank answer for {what} has {header['pages']} pages: "
            "read them all before you keep the table"
        )
    return header["lastupdated"], rows


def build_table(
    get_json: Callable[[str], Any] = http.get_json,
    states: frozenset[str] = EUROPEAN_STATES,
) -> dict[str, Any]:
    """Read the answers and build the table.

    Args:
        get_json: Reads the JSON answer of a URL.
        states: The two-letter codes to read. The states of `UNCOVERED` get no
            value and are not required.

    Returns:
        The reference year, the `lastupdated` date and the value of each state.

    Raises:
        UserError: An answer has more than one page, or a state is missing from
            an answer, or has no value in the reference year.
    """
    states = states - UNCOVERED
    updated, rows = read_rows(get_json(answer_url("mrnev=1")), "the latest values")
    years = {
        row["country"]["id"]: int(row["date"])
        for row in rows
        if row["country"]["id"] in states
    }
    missing = sorted(states - years.keys())
    if missing:
        raise UserError(f"no World Bank row for {', '.join(missing)}")
    year = min(years.values())

    updated, rows = read_rows(get_json(answer_url(f"date={year}")), f"{year}")
    values = {
        row["country"]["id"]: row["value"]
        for row in rows
        if row["country"]["id"] in states and row["value"] is not None
    }
    missing = sorted(states - values.keys())
    if missing:
        raise UserError(f"no World Bank value in {year} for {', '.join(missing)}")
    return {
        "year": year,
        "lastupdated": updated,
        "values": dict(sorted(values.items())),
    }


def write_table(table: dict[str, Any], path: Path = PATH) -> None:
    """Write the table as compact JSON with a final newline."""
    path.write_text(json.dumps(table, separators=(",", ":")) + "\n")


def main() -> None:
    """Read the World Bank answers and write the table."""
    logging.basicConfig(level=logging.INFO)
    table = build_table()
    write_table(table)
    logger.info("wrote %s states for %s", len(table["values"]), table["year"])


if __name__ == "__main__":
    main()
