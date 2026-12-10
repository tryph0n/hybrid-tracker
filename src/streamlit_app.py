"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
"""

import streamlit as st

from app import cache, sidebar
from tracker.clock import utc_today
from tracker.display import charts
from tracker.display.hub import (
    REPO_ID,
    UNREACHABLE,
    configured_revision,
)
from tracker.display.labels import (
    country_name,
)
from tracker.display.views import (
    COUNTRIES_HELP,
    ChartNotes,
    bars_min_width,
    coordinate_coverage,
    count_title,
    country_only_caption,
    footer_text,
    has_point,
    is_weekly,
    left_out_note,
    map_notes,
    no_country_line,
    no_country_places,
    no_country_title,
    outside_note,
    published_sources,
    sources_table,
    split_line,
    stacked_incidents,
    stop_mark,
    stop_text,
    tile_helps,
    timeline_notes,
    where_split,
    without_place,
)
from tracker.schema import (
    PUBLISHED_COLUMNS,
)
from tracker.sources import SOURCES
from tracker.sources.base import ContextSource

CHART_CONFIG = {"scrollZoom": False}
st.set_page_config(page_title="Europe Hybrid Incidents Tracker", layout="wide")

theme = charts.theme_of(st.context.theme.type == "dark")

configured = configured_revision()
all_events, data_revision, data_date, hub_failure, quality, context = cache.load_events(
    configured
)
published = published_sources(all_events, list(SOURCES))
listed_sources = published_sources(all_events, list(SOURCES), context)

st.title("Europe Hybrid Incidents Tracker")
st.markdown(
    "Maps and charts of drone incidents, sabotage, cyber incidents and other "
    "events in Europe since 2022, as open and NonCommercial datasets record them. "
    "A reported incident is not a confirmed one, "
    "and a confirmed one is not an attribution. An attribution is a statement "
    "of the source named in each event, not an established fact: use the filters."
)


filters, countries, period_note = sidebar.render(all_events, published)
today = utc_today()
tables = cache.filtered_tables(
    all_events, data_revision, today, filters, list(published)
)
if tables.month_note:
    period_note.caption(tables.month_note)


def chart_note(text: str) -> None:
    """Show the note of a chart as body text in a bordered block."""
    with st.container(border=True):
        st.markdown(text)


def chart_blocks(notes: ChartNotes) -> None:
    """Show the details of a chart, one block each, closed when the page loads."""
    for label, paragraphs in notes.blocks:
        with st.expander(label):
            for paragraph in paragraphs:
                st.markdown(paragraph)


stop_texts = [
    stop_text(stop, cache.SHOWN_NAMES[stop.source], SOURCES[stop.source].gap_reason)
    for stop in tables.stops
]
if tables.shown is None:
    st.info("No event matches these filters.")
    if stop_texts:
        chart_note("\n\n".join(stop_texts))
    st.stop()
rows, lines, listed, in_domain, by_country, official = (
    tables.shown.rows,
    tables.shown.lines,
    tables.shown.listed,
    tables.shown.in_domain,
    tables.shown.by_country,
    tables.shown.official,
)
link_sources = tables.shown.link_sources
countries_help = (
    f"{COUNTRIES_HELP} "
    f"{outside_note(tables.shown.outside, filters.countries, by_country.empty)}"
).strip()
last_30, previous_30 = tables.shown.last_30, tables.shown.previous_30


tiles = st.container(horizontal=True)
tile_help = tile_helps(
    countries_help,
    tables.shown.delayed_names,
    {country_name(code): n for code, n in official.items()},
)
tiles.metric(
    "Incidents",
    f"{len(lines):,}",
    help=tile_help["Incidents"],
    border=True,
)
tiles.metric("Countries", len(by_country), help=tile_help["Countries"], border=True)
tiles.metric(
    "Last 30 days",
    int(last_30),
    delta=int(last_30 - previous_30),
    delta_color="inverse",
    help=tile_help["Last 30 days"],
    border=True,
)
tiles.metric(
    "Officially attributed",
    tables.shown.official_count,
    help=tile_help["Officially attributed"],
    border=True,
)
with st.expander("What these numbers mean"):
    for label, text in tile_help.items():
        st.markdown(f"**{label}:** {text}")

weekly = is_weekly(filters.days)
st.divider()
st.subheader(f"Events per {'week' if weekly else 'month'}")
marks = tuple(
    (SOURCES[stop.source].short_name, stop_mark(stop.last_day, weekly))
    for stop in tables.stops
    if stop.shown
)
st.plotly_chart(
    cache.timeline_chart(tables.shown.timeline, theme, weekly, marks),
    config=CHART_CONFIG,
)
timeline_text = timeline_notes(stop_texts, left_out_note(tables.shown.left_out, weekly))
chart_note(timeline_text.visible)
chart_blocks(timeline_text)

st.divider()
st.subheader("Where")
located = lines[has_point(lines)]
coverage = coordinate_coverage(listed)
split = where_split(lines)
without_names = ", ".join(cache.SHOWN_NAMES[name] for name in coverage.sources_without)
bars = tables.shown.bars
st.markdown(
    split_line(split, countries_pointer="bars" if not bars.counts.empty else None)
)


BARS_SCROLL_KEY = "country_only_scroll"
BARS_CHART_KEY = "country_only_bars"


def bars_scroll_css(scroll_key: str, chart_key: str, min_width: int) -> str:
    """The style that lets the bars scroll sideways, and the page not.

    Streamlit never makes a chart wider than its parent, so the chart gets a
    minimum width and its keyed container scrolls. Drag and zoom stay off, so a
    swipe up or down over the chart still scrolls the page.

    Args:
        scroll_key: The key of the container around the chart.
        chart_key: The key of the chart.
        min_width: The least width of the chart, in pixels.
    """
    return (
        f"<style>.st-key-{scroll_key} {{ overflow-x: auto; }} "
        f".st-key-{chart_key} {{ min-width: {min_width}px; }}</style>"
    )


st.markdown(count_title(split.located, "at a place"))
if located.empty:
    st.info(
        "None of the selected events has coordinates. Sources with no "
        f"coordinates: {without_names}."
    )
else:
    st.plotly_chart(cache.points_map(located, in_domain, theme), config=CHART_CONFIG)
    chart_blocks(
        map_notes(
            stacked_incidents(located),
            [cache.SHOWN_NAMES[name] for name in coverage.sources_with],
            [cache.SHOWN_NAMES[name] for name in coverage.sources_without],
        )
    )
if split.countries_only:
    st.markdown(
        count_title(split.countries_only, "in a country only (no point on the map)")
    )
    if not bars.counts.empty:
        largest_bar = int(
            (bars.counts["solid"] + bars.counts["hatched"])
            .groupby(bars.counts["code"])
            .sum()
            .max()
        )
        with st.container(key=BARS_SCROLL_KEY):
            st.html(
                bars_scroll_css(
                    BARS_SCROLL_KEY,
                    BARS_CHART_KEY,
                    bars_min_width(bars.counts["code"].nunique(), largest_bar),
                )
            )
            st.plotly_chart(
                cache.country_only_chart(bars.counts, theme),
                config=CHART_CONFIG,
                key=BARS_CHART_KEY,
            )
    chart_note(country_only_caption(split.countries_only, bars, countries))

no_country_heading = no_country_title(split)
if no_country_heading:
    st.markdown(f"#### {no_country_heading}")
    st.markdown(no_country_line(split, no_country_places(lines)))
    st.dataframe(
        without_place(lines)[
            [
                "date",
                "date_precision",
                "place",
                "domain_label",
                "category_label",
                "title",
            ]
        ],
        hide_index=True,
        placeholder="",
        column_config={
            "date": st.column_config.DateColumn("Date", format="YYYY-MM-DD"),
            "date_precision": "Date precision",
            "place": "Place",
            "domain_label": "Domain",
            "category_label": "Category",
            "title": st.column_config.TextColumn("What", width="large"),
        },
    )

st.divider()
st.subheader("Incidents per country")
st.markdown("#### Incidents per country, states of the European list")
st.plotly_chart(cache.countries_map(by_country, theme), config=CHART_CONFIG)
chart_note(
    "Incidents per country, states of the European list only. An incident "
    "counts once in each country that one of its sources gives it."
)
st.markdown(f"#### Most affected countries (top {charts.TOP_COUNTRIES}, ties kept)")
st.plotly_chart(cache.countries_bar(by_country), config=CHART_CONFIG)
chart_note(
    "Counts every selected incident that names the country, with or without a "
    "point on the map."
)

st.divider()
st.subheader("Events")
st.caption(
    "One line for each incident. A value that the sources do not share is "
    "shown with the name of each source. The title, the dates and the place "
    "are those of the first source in the list of sources."
)
st.dataframe(
    lines[
        [
            "date",
            "end_date",
            "country_names",
            "domain_label",
            "category_label",
            "title",
            "status_label",
            "drone_presence_label",
            "attribution_label",
            "actor_names",
            "attributed_by_label",
            *[f"link_{name}" for name in link_sources],
        ]
    ],
    hide_index=True,
    column_config={
        "date": st.column_config.DateColumn("Date", format="YYYY-MM-DD"),
        "end_date": st.column_config.DateColumn("End date", format="YYYY-MM-DD"),
        "country_names": "Country",
        "domain_label": "Domain",
        "category_label": "Category",
        "title": st.column_config.TextColumn("What", width="large"),
        "status_label": "Status",
        "drone_presence_label": "Drone presence",
        "attribution_label": "Attribution",
        "actor_names": "Actors",
        "attributed_by_label": "Attributed by",
        **{
            f"link_{name}": st.column_config.LinkColumn(
                cache.SOURCE_NAMES[name], display_text="Open"
            )
            for name in link_sources
        },
    },
)


def selection_csv() -> str:
    """The CSV of the selection of this run, built when the reader clicks."""
    return listed.assign(
        date=listed["date"].dt.strftime("%Y-%m-%d"),
        end_date=listed["end_date"].dt.strftime("%Y-%m-%d"),
    )[PUBLISHED_COLUMNS].to_csv(index=False)


st.download_button(
    "Download selection (CSV)",
    data=selection_csv,
    file_name="hybrid_incidents.csv",
    mime="text/csv",
    on_click="ignore",
)

st.divider()
st.subheader("Sources")
st.dataframe(
    sources_table(all_events, quality, listed_sources, context, SOURCES),
    # A missing value shows as a blank cell, not "None", and Events stays a
    # number column, so it sorts as numbers.
    placeholder="",
    hide_index=True,
    column_config={
        "Events": st.column_config.NumberColumn(
            "Events",
            help="Blank: the source holds no incidents (see the note below).",
        ),
        "Downloaded": st.column_config.TextColumn(
            "Downloaded",
            help="Time of the download whose data this table shows.",
        ),
        "Updated by source": st.column_config.TextColumn(
            "Updated by source",
            help=(
                "Date of the last change that the source gives. "
                "Blank: the source gives no date. The To column gives the "
                "newest day of its data."
            ),
        ),
        "Link": st.column_config.LinkColumn("Link"),
    },
)
context_notes = [
    f"{SOURCES[name].short_name} holds {adapter.holds}, no incidents: its "
    "Events cell is blank."
    for name in listed_sources
    if isinstance(adapter := SOURCES[name].adapter, ContextSource)
]
if context_notes:
    st.caption(" ".join(context_notes))
st.caption(
    " ".join(
        f"{SOURCES[name].citation} {SOURCES[name].licence}." for name in listed_sources
    )
)
footer, failed = footer_text(
    repo_id=REPO_ID,
    revision=data_revision,
    revision_date=data_date,
    configured=configured,
    hub_failure=hub_failure,
    unreachable=UNREACHABLE,
)
if failed:
    st.markdown(footer)
else:
    st.caption(footer)
