"""The gettext function of the core and its lazy form.

This module has no Streamlit code and imports no other module of `tracker.display`:
the modules that hold interface strings import it. It does not set the language of the
whole process (the install function of gettext does): the
sessions of the page share one process. The language is read at each call from a
provider, so each session gets its own text. Code that runs with no session sets
its language for a block with `language_of`, which comes before the provider.

The catalogues are `locales/<lang>/LC_MESSAGES/messages.mo`, compiled from the
`.po` files (see the maintainer guide). A language with no compiled catalogue gives
the English text.
"""

import contextlib
import contextvars
import functools
import gettext as _gettext
from collections.abc import Callable, Iterator
from pathlib import Path

DEFAULT_LANGUAGE = "en"
LANGUAGES = {"en": "English", "fr": "Français"}
"""The languages of the page, by code, with their name in their own language."""
LOCALES = Path(__file__).resolve().parents[1] / "locales"
DOMAIN = "messages"

_provider: Callable[[], str] = lambda: DEFAULT_LANGUAGE


def set_language_provider(provider: Callable[[], str]) -> None:
    """Sets the function that gives the language code of the current session."""
    global _provider
    _provider = provider


_language: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "language", default=None
)


@contextlib.contextmanager
def language_of(code: str) -> Iterator[None]:
    """Sets the language of the code in the block, whatever the provider gives.

    The block is for code that runs with no session, such as a cached body that
    holds text. The language ends with the block, also when it raises, and a block
    inside another gives the outer language back. It is local to the thread (and to
    the task) that runs the block.

    Args:
        code: The language code, such as `fr`.
    """
    token = _language.set(code)
    try:
        yield
    finally:
        _language.reset(token)


def has_catalogue(code: str) -> bool:
    """Tells whether a language can be shown: English, or a compiled catalogue exists.

    The folder is read at each call, so a catalogue compiled later is seen.

    Args:
        code: The language code, such as `fr`.
    """
    return code == DEFAULT_LANGUAGE or bool(_gettext.find(DOMAIN, LOCALES, [code]))


@functools.cache
def _translations(language: str, localedir: Path) -> _gettext.NullTranslations:
    return _gettext.translation(DOMAIN, localedir, languages=[language], fallback=True)


def current_language() -> str:
    """Returns the language code of the block or of the session."""
    return _language.get() or _provider()


def _current() -> _gettext.NullTranslations:
    return _translations(current_language(), LOCALES)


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
