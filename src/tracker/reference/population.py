"""The population of the states of the European list, for one reference year.

`scripts/fetch_population.py` writes `population.json` from the World Bank
indicator `SP.POP.TOTL`; the file is checked in and refreshed by hand.
"""

import json
from pathlib import Path
from typing import NamedTuple

PATH = Path(__file__).with_name("population.json")


class Population(NamedTuple):
    """The population table: one year, one value for each covered state."""

    year: int
    """The reference year of every value."""

    updated: str
    """The `lastupdated` date of the World Bank answer, as `YYYY-MM-DD`."""

    values: dict[str, int]
    """The population of each state, by two-letter code. The Holy See (`VA`) has
    none: the World Bank does not cover it."""


def load_population(path: Path = PATH) -> Population:
    """Read the checked-in population table.

    Args:
        path: The JSON file written by `scripts/fetch_population.py`.

    Returns:
        The reference year, the date of the last update of the source and the
        population of each covered state, by two-letter code.
    """
    table = json.loads(path.read_text())
    return Population(table["year"], table["lastupdated"], table["values"])
