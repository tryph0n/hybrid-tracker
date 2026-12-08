"""A context source other than Stanford, for the tests of the registry code."""

import dataclasses
import io
from datetime import date

import pandas as pd

from tracker import sources
from tracker.sources import stanford
from tracker.sources.base import ContextSource
from tracker.store import Store

DAYS = [date(2026, 10, 30), date(2026, 10, 31)]
NEW_DAY_AT = pd.Timestamp("2026-11-01 05:00:00", tz="UTC")
MONTH = "2026-10"


class SecondContext(ContextSource):
    """A context source with its own key, table and month files of two columns."""

    key = "second"
    table = "second_table"
    holds = "a second table"

    def __init__(self, stored_days: bool = True, table_written: bool = True):
        self.calls: list[str] = []
        self.columns = ["day", "value"]
        self.has_days = stored_days
        self.table_written = table_written

    def path(self, month: str) -> str:
        return f"clean/{self.key}/{month}.parquet"

    def ingest(self, store: Store) -> None:
        self.calls.append("ingest")

    def rebuild(self, store: Store) -> bool:
        self.calls.append("rebuild")
        return self.has_days

    def has_table(self, store: Store) -> bool:
        self.calls.append("has_table")
        return self.table_written

    def stored_months(self, store: Store) -> list[str]:
        return [MONTH]

    def read_month(self, store: Store, month: str) -> bytes | None:
        return store.backend.read(self.path(month))

    def table_days(self, store: Store) -> pd.DataFrame | None:
        content = self.read_month(store, MONTH)
        if content is None:
            return None
        return pd.read_parquet(io.BytesIO(content), columns=["day"])

    def stored_days(self, store: Store) -> list[date]:
        return DAYS

    def new_day_stored_at(self, store: Store) -> pd.Timestamp | None:
        return NEW_DAY_AT


def register_second(monkeypatch, **options) -> SecondContext:
    """Add a second context source to the registry, with the Stanford data held apart."""
    adapter = SecondContext(**options)
    monkeypatch.setitem(
        sources.SOURCES,
        adapter.key,
        dataclasses.replace(sources.SOURCES[stanford.SOURCE], adapter=adapter),
    )
    monkeypatch.setitem(sources.CONTEXT_TABLES, adapter.key, adapter.table)
    return adapter


def put_month(store: Store, adapter: SecondContext, values: list[int]) -> bytes:
    """Store a month file of the second source, one row for each stored day."""
    frame = pd.DataFrame({"day": DAYS, "value": values})
    buffer = io.BytesIO()
    frame.to_parquet(buffer, index=False)
    store.backend.commit({adapter.path(MONTH): buffer.getvalue()}, "test")
    return buffer.getvalue()
