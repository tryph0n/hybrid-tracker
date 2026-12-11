"""The language of the session: its choice, its switch and the language of the page."""

import gettext
from pathlib import Path
from urllib.parse import urlencode

import streamlit as st

from app.state import DEFAULT_LANGUAGE, view_state
from tracker.display import i18n

LANGUAGES = {"en": "English", "fr": "Français"}
"""The languages of the page, by code, with their name in their own language."""

KEY = "language"
PARAM = "lang"


def valid(code: str | None) -> str | None:
    """Return the code if the page has this language, else None."""
    return code if code in LANGUAGES else None


def choose_language(
    from_address: list[str], from_session: str | None, locale: str | None
) -> str:
    """Return the language of the session.

    The order is the first valid value of `?lang=`, the value that the session holds, the
    language of the browser, then English. A value that is not a language of the
    page is skipped, so `?lang=de` leaves the next source in charge.

    Args:
        from_address: The values of `?lang=`, empty when the address has none.
        from_session: The language that the session holds, None on the first run.
        locale: The locale of the browser (`st.context.locale`), such as `fr-CA`.

    Returns:
        A code of `LANGUAGES`.
    """
    from_browser = locale.replace("_", "-").split("-")[0].lower() if locale else None
    return (
        next((code for code in from_address if valid(code)), None)
        or valid(from_session)
        or valid(from_browser)
        or DEFAULT_LANGUAGE
    )


def page_language(language: str, localedir: Path | None = None) -> str:
    """Return the language that the text of the page is in.

    The page is French only when the language is French and a compiled French
    catalogue exists, as the text stays English before it does.

    Args:
        language: The language of the session.
        localedir: The folder of the catalogues, that of the core by default.
    """
    if language == "fr" and gettext.find("messages", localedir or i18n.LOCALES, ["fr"]):
        return "fr"
    return DEFAULT_LANGUAGE


def language_script(language: str) -> str | None:
    """Return the script that sets `<html lang>`, None for any other value.

    The script runs with JavaScript allowed, so only a code of `LANGUAGES` is
    written into it, never a raw value of the address.
    """
    if valid(language) is None:
        return None
    return f"<script>document.documentElement.lang='{language}'</script>"


def with_language(query: str, language: str, in_address: bool) -> str:
    """Add the language to the shared query when the address carries it."""
    if not in_address:
        return query
    pair = urlencode({PARAM: language})
    return f"{query}&{pair}" if query else pair


def write_address() -> None:
    """Put the language that the switch holds into the address: runs on a change."""
    st.query_params[PARAM] = st.session_state[KEY]


def session_language() -> str:
    """Return the language of the current session, for the provider of the core."""
    return view_state().language


def render() -> None:
    """Draw the switch, register the provider and set the page language."""
    i18n.set_language_provider(session_language)
    view = view_state()
    view.language = choose_language(
        st.query_params.get_all(PARAM), st.session_state.get(KEY), st.context.locale
    )
    st.session_state[KEY] = view.language
    with st.container(horizontal=True):
        st.segmented_control(
            i18n.gettext("Language"),
            list(LANGUAGES),
            format_func=LANGUAGES.__getitem__,
            required=True,
            key=KEY,
            on_change=write_address,
            label_visibility="collapsed",
        )
        script = language_script(page_language(view.language))
        if script:
            st.html(script, width="content", unsafe_allow_javascript=True)
