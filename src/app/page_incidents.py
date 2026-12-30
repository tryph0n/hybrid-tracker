"""The Incidents page: the incident table, its search, the detail panel and downloads."""

from collections import Counter
from collections.abc import Callable, Sequence

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import (
    incident_table,
    page_lines,
    show_filter_line,
    shown_or_message,
    small,
)
from app.page_controls import (
    KEPT_SEARCH_KEY,
    KEPT_WHERE_KEY,
    SEARCH_KEY,
    WHERE_ALL,
    WHERE_KEY,
    incidents_start,
)
from app.state import page_view
from tracker.display.i18n import gettext, lazy_gettext, ngettext
from tracker.display.labels import FIELD_LABELS, SOURCE_NAMES, translated
from tracker.display.pages import INCIDENTS_PATH
from tracker.display.texts import as_written, where_label
from tracker.display.views import (
    WHERE_PARTS,
    Panel,
    cc_by_rows,
    incident_panel,
    member,
    published_csv,
    search_incidents,
    where_part,
)
from tracker.schema import PUBLISHED_COLUMNS
from tracker.sources import credit_lines, family_sources

URL_PATH = INCIDENTS_PATH
TITLE = lazy_gettext("Incidents")
DESCRIPTION = lazy_gettext(
    "The table of incidents with a search, a detail panel for each incident and the CSV downloads."
)
TABLE_KEY = "incidents_table"
DETAIL_KEY = "incidents_detail"
SEEN_KEY = "incidents_detail_seen"
MOVES_KEY = "incidents_detail_moves"


def scroll_html(moves: int) -> str:
    """The HTML of the frame that moves the page to the detail of the incident.

    The frame loads again only when this string changes, so each new choice
    passes a new count. The text is fixed and holds no style and no value of the
    data, because the frame runs with access to the page. The script does nothing
    when the page has no detail.

    Args:
        moves: The count of the moves of the page in this session.
    """
    return (
        f"<!-- {moves} --><script>try{{const detail=window.parent.document"
        f".querySelector('.st-key-{DETAIL_KEY}');"
        "if(detail){detail.scrollIntoView({block:'center'});}}catch(error){}</script>"
    )


def new_choice(cluster_id: str | None) -> bool:
    """Say whether the reader chose another line, and keep the line seen.

    Args:
        cluster_id: The cluster of the chosen line, None when no line is chosen
            or the choice has no panel.

    Returns:
        True for a first choice or a choice of another line; False for the same
        line as the last run, and when the choice is cleared.
    """
    seen = st.session_state.get(SEEN_KEY)
    st.session_state[SEEN_KEY] = cluster_id
    return cluster_id is not None and cluster_id != seen


def incidents_columns(where: str) -> list[str]:
    """The columns that the Incidents table shows, in this order.

    Args:
        where: The code of the place filter.

    Returns:
        Six columns, and Place after Country unless the place filter is "all":
        the other columns stay in the data and in the column menu.
    """
    return [
        "date",
        "country_names",
        *([] if where == WHERE_ALL else ["place"]),
        "title",
        "status_label",
        "attribution_label",
        "attributed_by_label",
    ]


def render(loaded: cache.Loaded) -> None:
    """Draw the title, the search box, the table of incidents, the detail panel and the downloads.

    The search text is in the address as `search`, and an empty box adds no
    parameter. The place is there as `where`, with a code that is the same in
    every language (`all`, `located`, `country` or `none`), and "all" is written
    too. The page writes both on each run, because a change of page clears the
    address of a parameter that no widget of the page is bound to. A box and a
    filter with no value in the session (a new session, or a return from another
    page) take the address when it holds `where` or `search` (a missing one
    gives an empty search or "all"), else the values of the last visit. The page
    draws a message and returns when the filters, the search or the place leave no
    incident.

    Args:
        loaded: The published data, from `cache.load`.
    """
    _, filters = page_view()
    st.title(gettext("Incidents"))
    line = page_lines(loaded)
    key = cache.state_key(loaded, filters)
    shown = shown_or_message(cache.tables_at(loaded, key))
    if shown is None:
        return
    st.caption(
        gettext(
            "One line for each incident. A value that the sources do not share is "
            "shown with the name of each source. The title, the dates and the "
            "place are those of the first source in the list of sources."
        )
    )
    if SEARCH_KEY not in st.session_state:
        start_values()
    text = st.text_input(
        gettext("Search"),
        key=SEARCH_KEY,
        placeholder=gettext("Search the title and the place"),
    )
    labels = where_labels(cache.where_split_of(shown.lines, key).at_sea)
    where = st.segmented_control(
        str(FIELD_LABELS["place"]),
        [WHERE_ALL, *WHERE_PARTS],
        format_func=labels.__getitem__,
        required=True,
        key=WHERE_KEY,
    )
    st.session_state[KEPT_SEARCH_KEY] = text
    st.session_state[KEPT_WHERE_KEY] = where
    assert where is not None, "the filter requires a choice"
    st.query_params[WHERE_KEY] = where
    if text.strip():
        st.query_params[SEARCH_KEY] = text
    elif SEARCH_KEY in st.query_params:
        del st.query_params[SEARCH_KEY]
    found = search_incidents(shown.listed, text)
    kept = member(shown.lines["cluster_id"], found)
    if where != WHERE_ALL:
        kept &= where_part(shown.lines) == where
    lines = shown.lines[kept]
    show_filter_line(line, loaded, len(lines))
    listed = shown.listed[member(shown.listed["cluster_id"], lines["cluster_id"])]
    if lines.empty:
        st.info(gettext("No incident matches this search and this place."))
        return
    link_sources = shown.link_sources
    hint = gettext("Choose a line of the table to see what each source records.")
    keys = gettext("With the keyboard, move to the line and press Shift+Space.")
    st.info(f"{hint} {keys}")
    chosen = incident_table(
        lines,
        link_sources,
        gettext("Incidents of the selection, one line for each incident"),
        with_place=True,
        column_order=incidents_columns(where),
        pin_date=True,
        key=TABLE_KEY,
        on_select="rerun",
        selection_mode="single-row",
    )

    panel = incident_panel(lines, listed, chosen.selection.rows)
    cluster_id = None
    if panel is not None:
        cluster_id = str(lines["cluster_id"].iloc[chosen.selection.rows[0]])
    moves = None
    if new_choice(cluster_id):
        moves = st.session_state.get(MOVES_KEY, 0) + 1
        st.session_state[MOVES_KEY] = moves
    if panel is not None:
        draw_panel(panel, moves)

    def csv_of(rows: pd.DataFrame) -> Callable[[], str]:
        """The builder of the CSV of `rows`, called when the reader clicks."""

        def build() -> str:
            return published_csv(rows)

        return build

    cc_by = cc_by_rows(listed, loaded.events, family_sources("open"))
    with st.container(horizontal=True):
        st.download_button(
            gettext("Download selection, CC BY (CSV)"),
            data=csv_of(cc_by),
            file_name="hybrid_incidents_cc_by.csv",
            mime="text/csv",
            on_click="ignore",
            key="download_cc_by",
            icon=":material/download:",
            disabled=cc_by.empty,
        )
        st.download_button(
            gettext("Download selection, CC BY-NC (CSV)"),
            data=csv_of(listed),
            file_name="hybrid_incidents_cc_by_nc.csv",
            mime="text/csv",
            on_click="ignore",
            key="download_cc_by_nc",
            icon=":material/download:",
        )
    if cc_by.empty:
        st.caption(gettext("No row of the selection comes from a CC BY source."))
    else:
        credits_of_file(gettext("Credits of the CC BY file:"), "open", cc_by)
    credits_of_file(gettext("Credits of the CC BY-NC file:"), "nc", listed)


def start_values() -> None:
    """Set the search and the place of a session that has no value for them."""
    st.session_state[SEARCH_KEY], st.session_state[WHERE_KEY] = incidents_start()


def where_labels(at_sea: bool) -> dict[str, str]:
    """The label of each choice of the filter by place, in the language of the session.

    Args:
        at_sea: True when every incident with no country of the page is at sea,
            as `WhereSplit.at_sea` says: the filter then names `none` as its tile.
    """
    return {
        WHERE_ALL: gettext("All"),
        **{code: where_label(code, at_sea) for code in WHERE_PARTS},
    }


def credits_of_file(heading: str, family: str, rows: pd.DataFrame) -> None:
    """Draw the credits of a file: each source that has a row in it, each reference.

    Args:
        heading: The line that names the file, such as "Credits of the CC BY file:".
        family: The licence family of the file.
        rows: The rows of the file.
    """
    items = [
        line.removeprefix("- ") for line in credit_lines(family, set(rows["source"]))
    ]
    st.markdown(
        small(heading) + "\n\n" + "\n".join(f"- {small(item)}" for item in items)
    )


def record_names(sources: Sequence[str]) -> list[str]:
    """The name of each record of an incident: its source, with a number when the source has several.

    Each name is used once, because `st.table` stops on two columns with one name.

    Args:
        sources: The source of each record, in the order of the panel.
    """
    totals = Counter(sources)
    seen: Counter[str] = Counter()
    names = []
    for source in sources:
        seen[source] += 1
        name = SOURCE_NAMES[source]
        if totals[source] > 1:
            name = gettext(
                "%(source)s, record %(number)d", source=name, number=seen[source]
            )
        names.append(name)
    return names


def draw_panel(panel: Panel, moves: int | None = None) -> None:
    """Draw the panel of the chosen incident: the counts and the period, then one block for each row.

    The heading sits in a keyed container that is always horizontal, so the frame
    that moves the page adds no gap when a later run leaves it out.

    Args:
        panel: The panel, from `incident_panel`.
        moves: The count of the moves of the page when this run follows a new
            choice, else None.
    """
    with st.container(key=DETAIL_KEY, horizontal=True, wrap=False):
        with st.container():
            st.header(gettext("Detail of the incident"))
        if moves is not None:
            st.iframe(
                scroll_html(moves),
                width=1,
                height=1,
                tab_index=-1,
                alt=gettext("Moves the page to the detail of the chosen incident"),
            )
    records = ngettext("%(count)d record", "%(count)d records", panel.n_records)
    sources = ngettext("%(count)d source", "%(count)d sources", panel.n_sources)
    st.markdown(
        gettext(
            "%(records)s from %(sources)s (also counts the sources outside the filters)",
            records=records,
            sources=sources,
        )
    )
    if panel.period is not None:
        first, last = panel.period
        st.markdown(
            gettext(
                "First day that the records of %(source)s give: %(first)s. "
                "Last day: %(last)s.",
                source=SOURCE_NAMES[panel.rows[0]["source"]],
                first=first,
                last=last,
            )
        )
    labels = translated(FIELD_LABELS)
    names = record_names([row["source"] for row in panel.rows])
    for name, row, words in zip(names, panel.rows, panel.words, strict=True):
        shown = row | words | {"source": SOURCE_NAMES[row["source"]]}
        with st.container(border=True):
            st.markdown(f"**{name}**")
            st.table(
                pd.DataFrame(
                    {
                        "field": [labels[column] for column in shown],
                        "value": [as_written(value) for value in shown.values()],
                    }
                ).set_index("field"),
                alt=gettext(
                    "Fields of the chosen incident from %(record)s",
                    record=name,
                ),
                hide_header=True,
            )
            if row["url"]:
                st.link_button(
                    gettext("Open the source page"),
                    row["url"],
                    icon=":material/open_in_new:",
                )
    with st.expander(gettext("All fields")):
        st.table(
            pd.DataFrame(
                [
                    [as_written(row[column]) for row in panel.rows]
                    for column in PUBLISHED_COLUMNS
                ],
                index=[f"`{column}`" for column in PUBLISHED_COLUMNS],
                columns=names,
            ).rename_axis(gettext("Field")),
            alt=gettext(
                "All the fields of the chosen incident, one column for each record"
            ),
        )
