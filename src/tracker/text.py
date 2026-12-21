"""Text rules shared by the data run and the adapters."""

import unicodedata


def strip_marks(text: str) -> str:
    """Remove the accents of a text: Unicode NFKD, then the combining marks dropped."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))
