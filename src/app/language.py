"""The language of the session: its choice, its switch and the language of the page."""

import gettext

import streamlit as st

from app.state import view_state
from tracker.display import i18n

LANGUAGES = {"en": "English", "fr": "Français"}
"""The languages of the page, by code, with their name in their own language."""

KEY = "language"
PARAM = "lang"
IN_ADDRESS_KEY = "language_in_address"


def valid(code: str | None) -> str | None:
    """Return the code if the page has this language, else None."""
    return code if code in LANGUAGES else None


def offered() -> list[str]:
    """Return the codes of the languages that the page can show.

    English is always offered. Another language is offered only when its compiled
    catalogue is in the locale folder, as gettext gives the English text without
    it. The folder is read at each call, so a catalogue added later is seen.
    """
    return [
        code
        for code in LANGUAGES
        if code == i18n.DEFAULT_LANGUAGE
        or gettext.find(i18n.DOMAIN, i18n.LOCALES, [code])
    ]


def choose_language(
    from_address: list[str],
    from_session: str | None,
    locale: str | None,
    offered_codes: list[str],
) -> str:
    """Return the language of the session.

    The order is the first offered value of `?lang=`, the value that the session
    holds, the language of the browser, then English. A value that the page does not
    offer is skipped, so `?lang=de` leaves the next source in charge.

    Args:
        from_address: The values of `?lang=`, empty when the address has none.
        from_session: The language that the session holds, None on the first run.
        locale: The locale of the browser (`st.context.locale`), such as `fr-CA`.
        offered_codes: The codes that the page offers (`offered()`).

    Returns:
        A code of `offered_codes`.
    """
    from_browser = locale.replace("_", "-").split("-")[0].lower() if locale else None
    return next(
        (
            code
            for code in [*from_address, from_session, from_browser]
            if code in offered_codes
        ),
        i18n.DEFAULT_LANGUAGE,
    )


def language_script(language: str) -> str | None:
    """Return the script that sets `<html lang>`, None for any other value.

    The script runs with JavaScript allowed, so only a code of `LANGUAGES` is
    written into it, never a raw value of the address.
    """
    if valid(language) is None:
        return None
    return f"<script>document.documentElement.lang='{language}'</script>"


def write_address() -> None:
    """Put the language that the switch holds into the address: runs on a change."""
    st.query_params[PARAM] = st.session_state[KEY]


def keep_in_address(language: str) -> None:
    """Keep `lang` in the address of a session whose address held it.

    A switch to another page clears the parameters that no widget is bound to, so
    the address would lose `lang` and a copy of it would open in the language of
    the browser. A session whose address never held `lang` gets none.

    Args:
        language: The language of the session.
    """
    if st.query_params.get_all(PARAM):
        st.session_state[IN_ADDRESS_KEY] = True
    elif st.session_state.get(IN_ADDRESS_KEY):
        st.query_params[PARAM] = language


def session_language() -> str:
    """Return the language of the current session, for the provider of the core."""
    return view_state().language


def render() -> None:
    """Draw the switch if the page offers a choice, and set the page language."""
    i18n.set_language_provider(session_language)
    view = view_state()
    codes = offered()
    view.language = choose_language(
        st.query_params.get_all(PARAM),
        st.session_state.get(KEY),
        st.context.locale,
        codes,
    )
    st.session_state[KEY] = view.language
    keep_in_address(view.language)
    with st.container(horizontal=True):
        if len(codes) > 1:
            st.segmented_control(
                i18n.gettext("Language"),
                codes,
                format_func=LANGUAGES.__getitem__,
                required=True,
                key=KEY,
                on_change=write_address,
                label_visibility="collapsed",
            )
        script = language_script(view.language)
        if script:
            st.html(script, width="content", unsafe_allow_javascript=True)
