"""Keyed selectbox and multiselect that keep their value when the text of the value changes.

Streamlit 1.68.0 carries the selection of these widgets as the text of the
option, and sends a value to the browser only when it is reset or written to
the session state. When the text of a kept value changes (a switch of the
language, a new count in the text), the browser goes on to send the old text,
and the next run drops the value (Streamlit issue 17175). The functions here
write the value again to the session state when only its text changed, so that
Streamlit sends the new text. A keyed widget whose text can change in a session
is drawn through them. Remove them when a Streamlit release fixes the issue.
"""

from collections.abc import Callable, Sequence
from typing import Any

import streamlit as st


def resend_on_new_text(
    key: str, options: Sequence[Any], format_func: Callable[[Any], str]
) -> None:
    """Write the value of a widget again when only the text of its value changed.

    Call it before the widget is drawn. The texts of the last run are kept
    under a session key that no widget owns.

    Args:
        key: The key of the widget.
        options: The options of the widget on this run.
        format_func: The function that gives the text of an option.
    """
    if key not in st.session_state:
        return
    value = st.session_state[key]
    values = value if isinstance(value, list) else [value]
    now = [(v, format_func(v)) for v in values if v in options]
    store = f"{key}_option_texts"
    before = st.session_state.get(store)
    if (
        before is not None
        and before != now
        and [v for v, _ in before] == [v for v, _ in now]
    ):
        st.session_state[key] = value
    st.session_state[store] = now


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
    resend_on_new_text(key, options, format_func)
    return st.selectbox(label, options, format_func=format_func, key=key, **kwargs)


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
    resend_on_new_text(key, options, format_func)
    return st.multiselect(label, options, format_func=format_func, key=key, **kwargs)
