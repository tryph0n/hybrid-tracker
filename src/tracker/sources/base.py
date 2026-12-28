"""Base class of each kind of source."""

import io
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from datetime import date

import pandas as pd

from tracker import http
from tracker.layout import month_path
from tracker.store import Payload, Store


def translatable(message: str) -> str:
    """Mark a text of the registry for the catalogue and return it unchanged.

    The registry may not import `tracker.display` (layer rule), so it cannot call
    gettext. The extract of the catalogue finds this marker, and the page that
    shows the text translates it.
    """
    return message


class EventSource(ABC):
    """A source whose clean table holds events of the unified schema.

    A subclass sets `key` and defines the three steps. A subclass with a
    missing step fails when it is created, so a registry that creates it fails
    at import.
    """

    key: str
    """The key of the source in `SOURCES`, and the `source` of its payloads and
    rows."""

    @abstractmethod
    def extract(self) -> list[Payload]:
        """Download the files of the source, as they are served, with no mapping.

        Returns:
            One payload for each file.

        Raises:
            OSError: A download failed.
        """

    @abstractmethod
    def normalize(self, files: Mapping[str, bytes]) -> pd.DataFrame:
        """Map the stored payloads to events of the unified schema.

        Reads nothing but `files`: no network access.

        Args:
            files: The bytes of the payloads, by file name.

        Returns:
            The events, with exactly the columns of `tracker.schema.COLUMNS`.
        """

    @abstractmethod
    def updated_by_source(self, files: Mapping[str, bytes]) -> str | None:
        """Read the date of the last change that the source gives.

        It reads the stored payloads, with no network access. It never reads an
        HTTP header that only tells when a server cache took the file. It has
        no default: each source says which date it gives.

        Args:
            files: The bytes of the payloads, by file name.

        Returns:
            The date as UTC ISO 8601 text (see `tracker.clock.utc_text`), or None
            when the source gives none.
        """

    def download(self, name: str, url: str, *, timeout: int = http.TIMEOUT) -> Payload:
        """Download one file and keep its bytes unchanged.

        Args:
            name: The file name of the payload.
            url: The URL to request.
            timeout: Seconds to wait for the server.

        Returns:
            The payload, with the key of the source, the URL that was asked for
            and the real HTTP status.

        Raises:
            OSError: The request failed, or the server answered outside 2xx.
        """
        answer = http.get(url, timeout=timeout)
        return Payload(self.key, name, answer.content, url, answer.status)


class ContextSource(ABC):
    """A source whose clean table is month files of its own shape, not events.

    The source fetches and writes its table itself. The quality check counts
    no event for it.
    """

    key: str
    """The key of the source in `SOURCES`, and the `source` of its payloads."""

    table: str
    """The folder of the month files in a published dataset."""

    columns: list[str]
    """The columns of a month file, in order. A month file with other columns
    fails the build."""

    holds: str
    """A short text that says what the table holds, for the note under the
    Sources table of the app.

    The note puts the text inside a sentence ("<name> holds <text>, no
    incidents: ..."), so it starts in lower case, unless its first word is a
    name or an abbreviation."""

    max_new_day_age_days: int = 7
    """The quality check opens a cause when no run has stored a new day for more
    than this number of days. A source that publishes less often sets more."""

    @abstractmethod
    def ingest(self, store: Store) -> None:
        """Download what is new, keep the payloads, then write the clean table.

        Args:
            store: The raw store.
        """

    @abstractmethod
    def rebuild(self, store: Store) -> bool:
        """Write the clean table again from the stored payloads, offline.

        Args:
            store: The raw store.

        Returns:
            False when the store holds no day, true otherwise.
        """

    @abstractmethod
    def has_table(self, store: Store) -> bool:
        """Whether the clean store holds a month file of the table.

        Args:
            store: The raw store.
        """

    @abstractmethod
    def stored_months(self, store: Store) -> list[str]:
        """The months of the stored days, oldest first.

        Args:
            store: The raw store.

        Returns:
            The months as `YYYY-MM`.
        """

    def read_month(self, store: Store, month: str) -> bytes | None:
        """Read the month file of the clean store.

        Args:
            store: The raw store.
            month: The month, as `YYYY-MM`.

        Returns:
            The bytes of the file, or None when the clean store holds none.
        """
        return store.backend.read(month_path(self.key, month))

    def read_months(
        self, store: Store, months: Sequence[str], columns: list[str]
    ) -> pd.DataFrame | None:
        """Read some columns of the month files in the clean store.

        Args:
            store: The raw store.
            months: The months to read, as `YYYY-MM`.
            columns: The columns to read.

        Returns:
            The columns of the month files that exist, one after the other, or
            None when the clean store holds none of them.
        """
        frames = []
        for month in months:
            content = self.read_month(store, month)
            if content is not None:
                frames.append(pd.read_parquet(io.BytesIO(content), columns=columns))
        return pd.concat(frames, ignore_index=True) if frames else None

    def table_days(self, store: Store) -> pd.DataFrame | None:
        """Read the `day` column of the month files in the clean store.

        Args:
            store: The raw store.

        Returns:
            The column `day` of the months of `stored_months`, or None when the
            clean store holds no month file of them.
        """
        return self.read_months(store, self.stored_months(store), ["day"])

    def extra_causes(self, store: Store) -> list[str]:
        """The causes of an alert that this source checks itself, none by default.

        The quality check adds them to its own causes of the source.

        Args:
            store: The raw store.

        Returns:
            One text for each current cause, empty when there is none.
        """
        return []

    @abstractmethod
    def stored_days(self, store: Store) -> list[date]:
        """The days of the stored data of the source, oldest first.

        A source may read them from the raw store or from the clean store.

        Args:
            store: The raw store.
        """

    @abstractmethod
    def new_day_stored_at(self, store: Store) -> pd.Timestamp | None:
        """Time of the latest run that stored a day newer than all earlier days.

        Args:
            store: The raw store.

        Returns:
            The time, or None when no run did.
        """
