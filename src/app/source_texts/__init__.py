"""The texts of the sections under "Each source" on the Data and method page.

This package is the one home of these texts, with one module for each source, and
the two tables below give them by registry key. `data_sources` draws the sections
from the tables. To add a section, add its module and its line in a table: no code
that draws the page changes.
"""

from collections.abc import Callable

from app.source_texts import (
    cedb,
    eodi,
    eurepoc,
    euvsdisinfo,
    geonames,
    leiden,
    misp_galaxy,
    stanford,
)
from app.source_texts.base import ReferenceText, SourceText

SOURCE_TEXTS: dict[str, Callable[[], SourceText]] = {
    "cedb": cedb.text,
    "eodi": eodi.text,
    "eurepoc": eurepoc.text,
    "euvsdisinfo": euvsdisinfo.text,
    "leiden": leiden.text,
    "stanford": stanford.text,
}
"""The text of each entry of `SOURCES`, by its key.

A function builds it at each call, because a link to a section of the page or a
number is written in the language of the session.
"""

REFERENCE_TEXTS: dict[str, Callable[[], ReferenceText]] = {
    "geonames": geonames.text,
    "misp_galaxy": misp_galaxy.text,
}
"""The text of each entry of `REFERENCES`, by its key, built in the same way."""
