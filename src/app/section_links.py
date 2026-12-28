"""The link to a section of a page: the page stays on the section while it loads.

Streamlit scrolls once to the section that the address names, when it draws the
heading. At that time the tables above do not have their height yet and the text
below is not there, so the page ends above the section (issue #851).
"""

import streamlit as st

SECTION_SCRIPT = """<script>(() => {
    if (window.sectionLinkDone) return;
    window.sectionLinkDone = true;
    const id = location.hash.slice(1);
    const page = document.querySelector('.st-key-page');
    if (!id || !page) return;
    let box = page.parentElement;
    while (box && !/auto|scroll/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
    if (!box) return;

    const heading = () => document.getElementById(id);
    const acts = new AbortController();
    let top, height;
    const follow = new ResizeObserver(() => {
        heading()?.scrollIntoView();
        top = box.scrollTop;
        height = box.scrollHeight;
    });
    const leave = () => {
        acts.abort();
        follow.disconnect();
        // Without its anchor in the address, Streamlit does not scroll to a heading
        // that it draws after the act of the reader.
        if (!heading()) history.replaceState(history.state, '', location.pathname + location.search);
    };

    const names = ['pointerdown', 'keydown', 'click', 'wheel'];
    const options = {capture: true, passive: true, signal: acts.signal};
    for (const name of names) addEventListener(name, leave, options);
    // A scroll with no change of height is an act too: the scroll bar, a screen reader.
    box.addEventListener('scroll', () => {
        if (box.scrollHeight === height && Math.abs(box.scrollTop - top) > 1) leave();
    }, options);

    // The acts from before this script. The browser counts them, but not the wheel
    // (Safari counts none before version 26.2).
    const drawn = heading();
    if (
        names.some((name) => performance.eventCounts?.get(name)) ||
        (drawn ? drawn.getBoundingClientRect().top < 0 : box.scrollTop > 0)
    ) leave();
    else follow.observe(page);
})()</script>"""
"""Keeps the section that the address names at the top of the window.

The script scrolls to the section again each time the height of the page changes,
and stops for good at the first act of the reader. Its text is fixed: it reads the
anchor in the browser and uses it only to find an element by its id. It runs once
for each load of the document, not again when the page runs again.

Limit: the script starts after the first texts of the page. When the section is
already drawn and is not above the window, it cannot tell a reader who turned the
wheel before its start from the scroll of Streamlit, and goes to the section once more.
In Safari before version 26.2, the same holds for a click and a key.
"""


def render() -> None:
    """Send the script to the browser: the entry point calls it once for all pages."""
    st.html(SECTION_SCRIPT, width="content", unsafe_allow_javascript=True)
