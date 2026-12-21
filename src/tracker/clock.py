"""The current day, in UTC like the stored event dates."""

from datetime import UTC, datetime

import pandas as pd


def utc_now() -> pd.Timestamp:
    """The current time, in UTC."""
    return pd.Timestamp.now(tz="UTC")


def utc_today() -> pd.Timestamp:
    """Midnight of the current UTC day, without a time zone: the type of the event dates."""
    return utc_now().tz_localize(None).normalize()


def utc_text(moment: datetime | pd.Timestamp) -> str:
    """A time as UTC text with seconds, for example 2025-03-04T14:46:34Z.

    Args:
        moment: The time. A datetime with no zone is read in the zone of
            the machine; a pandas Timestamp must have a zone.

    Returns:
        The time converted to UTC, as YYYY-MM-DDTHH:MM:SSZ.
    """
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def source_time_text(text: str) -> str:
    """A time text of a source as UTC text with seconds, for example 2025-03-04T14:46:34Z.

    Unlike `utc_text`, a time with no zone is UTC, so the result does not depend
    on the zone of the machine. A date with no time is midnight UTC.

    Args:
        text: The time as ISO 8601, with a final `Z`, with an offset or with no zone.

    Returns:
        The time converted to UTC, as YYYY-MM-DDTHH:MM:SSZ.

    Raises:
        ValueError: The text is not ISO 8601.
    """
    moment = datetime.fromisoformat(text.strip())
    return utc_text(moment if moment.tzinfo else moment.replace(tzinfo=UTC))
