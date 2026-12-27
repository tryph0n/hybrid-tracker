"""The numbers that define the method of the data run.

Each number is set here once. The data run reads them (`tracker.pipeline`), and
a page of the app that states them reads the same values, so the page cannot go
out of date. This module imports nothing, so the app can import it without the
packages of the data run.
"""

DISTANCE_KM = 25.0
"""Two rows of different sources that are less than this many kilometres apart
may record the same incident (de-duplication, match by distance)."""

WORD_THRESHOLD = 75.0
"""Minimum similarity between two words, on a scale from 0 to 100 (rapidfuzz
ratio), for the words to count as the same word when titles are compared."""

TITLE_THRESHOLD = 40.0
"""Minimum similarity between two titles, on a scale from 0 to 100, for rows
with the same place to match when they are not close enough by distance."""

MAX_SHRINK = 0.05
"""Largest share (0.05 is 5 %) of the stored events that a refresh may lose.
A refresh that loses more is rejected: it is more likely an upstream outage
than a real correction. Kept small because one missing upstream file can be only
about 15 % of a source."""

MAX_FETCH_AGE_DAYS = 3
"""Number of days without a successful fetch after which a live source gets an
alert cause."""
