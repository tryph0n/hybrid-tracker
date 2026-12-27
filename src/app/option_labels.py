"""Keyed selectbox and multiselect that keep their value when the text of the value changes.

Streamlit 1.68.0 carries the selection of these widgets as the text of the
option, and sends a value to the browser only when it is reset or written to
the session state. When the text of a kept value changes (a switch of the
language, a new count in the text), the browser goes on to send the old text,
and the next run drops the value (Streamlit issue 17175). The functions here
write the value again to the session state when only its text changed, so that
Streamlit sends the new text. A keyed widget whose text can change in a session
is drawn through them. `st.radio` and `st.select_slider` have the same fault, so
the first use of one needs a function here.

With `index=` or `default=`, Streamlit logs once for each process that the widget
was "created with a default value but also had its value set via the Session State
API". The line is harmless. Remove the module when a Streamlit release fixes the
issue (draft fix: pull request 17232).
"""

from collections.abc import Callable, Sequence
from typing import Any

import streamlit as st


def _store(key: str) -> str:
    return f"{key}_option_texts"


def _texts(
    value: Any, options: Sequence[Any], format_func: Callable[[Any], str]
) -> list[tuple[Any, str]]:
    values = value if isinstance(value, list) else [value]
    return [(v, format_func(v)) for v in values if v in options]


def _resend_on_new_text(
    key: str, options: Sequence[Any], format_func: Callable[[Any], str]
) -> None:
    """Write the value of a widget again when only the text of its value changed.

    Call it before the widget is drawn. The texts of the last draw are kept
    under a session key that no widget owns, saved after each draw.

    Args:
        key: The key of the widget.
        options: The options of the widget on this run.
        format_func: The function that gives the text of an option.
    """
    before = st.session_state.get(_store(key))
    if before is None or key not in st.session_state:
        return
    value = st.session_state[key]
    now = _texts(value, options, format_func)
    if before != now and [v for v, _ in before] == [v for v, _ in now]:
        st.session_state[key] = value


def selectbox(
    label: str,
    options: Sequence[Any],
    *,
    key: str,
    format_func: Callable[[Any], str] = str,
    **kwargs: Any,
) -> Any:
    """Draw a keyed `st.selectbox` that keeps its value when its text changes.

    Args:
        label: The label of the widget.
        options: The options.
        key: The key of the widget.
        format_func: The function that gives the text of an option.
        **kwargs: Other arguments of `st.selectbox`.

    Returns:
        The chosen option.
    """
    _resend_on_new_text(key, options, format_func)
    value = st.selectbox(label, options, format_func=format_func, key=key, **kwargs)
    st.session_state[_store(key)] = _texts(value, options, format_func)
    return value


def multiselect(
    label: str,
    options: Sequence[Any],
    *,
    key: str,
    format_func: Callable[[Any], str] = str,
    **kwargs: Any,
) -> list:
    """Draw a keyed `st.multiselect` that keeps its values when their text changes.

    Args:
        label: The label of the widget.
        options: The options.
        key: The key of the widget.
        format_func: The function that gives the text of an option.
        **kwargs: Other arguments of `st.multiselect`.

    Returns:
        The chosen options.
    """
    _resend_on_new_text(key, options, format_func)
    value = st.multiselect(label, options, format_func=format_func, key=key, **kwargs)
    st.session_state[_store(key)] = _texts(value, options, format_func)
    return value
