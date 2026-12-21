"""The gettext function of the core and its lazy form.

This module has no Streamlit code and imports no other module of `tracker.display`:
the modules that hold interface strings import it. It does not set the language of the
whole process (the install function of gettext does): the
sessions of the page share one process. The language is read at each call from a
provider, so each session gets its own text.

The catalogues are `locales/<lang>/LC_MESSAGES/messages.mo`, compiled from the
`.po` files (see the maintainer guide). A language with no compiled catalogue gives
the English text.
"""

import functools
import gettext as _gettext
from collections.abc import Callable
from pathlib import Path

DEFAULT_LANGUAGE = "en"
LOCALES = Path(__file__).resolve().parents[1] / "locales"
DOMAIN = "messages"

_provider: Callable[[], str] = lambda: DEFAULT_LANGUAGE


def set_language_provider(provider: Callable[[], str]) -> None:
    """Sets the function that gives the language code of the current session."""
    global _provider
    _provider = provider


@functools.cache
def _translations(language: str, localedir: Path) -> _gettext.NullTranslations:
    return _gettext.translation(DOMAIN, localedir, languages=[language], fallback=True)


def _current() -> _gettext.NullTranslations:
    return _translations(_provider(), LOCALES)


def gettext(message: str, **params: object) -> str:
    """Translates a message into the language of the current session.

    Args:
        message: The English text, with named placeholders such as `%(name)s`.
        **params: The values of the placeholders.

    Returns:
        The translated text with the placeholders filled, an empty text for an
        empty message (a compiled catalogue maps it to its header), and the
        English text when the language has no catalogue or no entry.
    """
    if not message:
        return ""
    text = _current().gettext(message)
    return text % params if params else text


def ngettext(singular: str, plural: str, count: int, **params: object) -> str:
    """Translates a message with a plural form.

    Args:
        singular: The English text for one item.
        plural: The English text for other counts.
        count: The number that picks the form, with the rules of the language.
        **params: The values of the placeholders, besides `count`.

    Returns:
        The translated text. `%(count)d` in the message gets `count`.
    """
    text = _current().ngettext(singular, plural, count)
    return text % {"count": count, **params}


class LazyString:
    """A message that is translated each time it is turned into a text.

    A module-level constant holds one of these, because a plain call would
    translate once, at import, in the language of that moment.
    """

    def __init__(self, message: str, **params: object) -> None:
        self._message = message
        self._params = params

    def __str__(self) -> str:
        """Returns the message in the language of the current session."""
        return gettext(self._message, **self._params)


def lazy_gettext(message: str, **params: object) -> LazyString:
    """Marks a message for extraction and translates it when it is used."""
    return LazyString(message, **params)
