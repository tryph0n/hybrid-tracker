"""A stored EUvsDisinfo table for the tests of the registry code."""

from test_euvsdisinfo_head import body
from test_euvsdisinfo_table import case

from tracker.sources import euvsdisinfo
from tracker.store import Payload, Store

FEBRUARY_1 = 1769904000
"""Midnight UTC of 2026-02-01, before the date of the clock of the quality tests."""


def put_cases(store: Store) -> None:
    """Store one page of two cases and the month file made from it, as a run does."""
    store.save(
        Payload(
            euvsdisinfo.SOURCE,
            "cases-0.json",
            body([case("a", FEBRUARY_1), case("b", FEBRUARY_1)]),
            "cases?limit=100&offset=0",
            200,
        )
    )
    euvsdisinfo.write_months(store)
