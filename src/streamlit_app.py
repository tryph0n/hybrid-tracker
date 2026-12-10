"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
"""

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tracker.clock import utc_today
from tracker.display import charts
from tracker.display.hub import (
    REPO_ID,
    UNREACHABLE,
    configured_revision,
    load_published,
    snapshot_dir,
)
from tracker.display.labels import (
    ATTRIBUTION_LABELS,
    CATEGORY_LABELS,
    DARK_PALETTE,
    DOMAIN_LABELS,
    EVENT_STATUS_LABELS,
    LIGHT_PALETTE,
    NEUTRAL,
    country_name,
)
from tracker.display.views import (
    COUNTRIES_HELP,
    ChartNotes,
    Filters,
    Tables,
    bars_grid,
    bars_min_width,
    build_tables,
    coordinate_coverage,
    count_title,
    country_only_caption,
    domain_hover,
    footer_text,
    is_weekly,
    left_out_note,
    map_notes,
    name_px,
    no_country_line,
    no_country_places,
    no_country_title,
    outside_note,
    prepare_events,
    published_sources,
    shown_name,
    sources_table,
    split_line,
    stop_mark,
    stop_text,
    tile_helps,
    timeline_notes,
    where_split,
    without_place,
)
from tracker.schema import (
    ATTRIBUTIONS,
    CATEGORIES,
    CATEGORY_DOMAINS,
    DOMAINS,
    EVENT_STATUSES,
    PUBLISHED_COLUMNS,
)
from tracker.sources import SOURCES
from tracker.sources.base import ContextSource

PERIODS = {
    "All time": None,
    "Last 12 months": 365,
    "Last 90 days": 90,
    "Last 30 days": 30,
}

# Figures that the sessions share, keyed by all their inputs: the cache is bounded
# because the host has 512 MB.
FIGURE_CACHE_ENTRIES = 64

# Tables that the sessions share, one for each filter state: bounded for the same reason.
TABLE_CACHE_ENTRIES = 32

SOURCE_NAMES = {name: source.short_name for name, source in SOURCES.items()}
GAP_REASONS = {name: source.gap_reason for name, source in SOURCES.items()}
SHOWN_NAMES = {
    name: shown_name(source.short_name, source.title)
    for name, source in SOURCES.items()
}


@st.cache_data(ttl="1h", max_entries=2)
def load_events(
    revision: str,
) -> tuple[
    pd.DataFrame,
    str,
    str,
    str,
    pd.DataFrame | None,
    dict[str, tuple[date, date] | None],
]:
    """Load and prepare the published events: the Hub is read once an hour.

    Returns:
        The events, the revision read, its date and whether the bundled
        snapshot was used because the Hub could not be read, the quality
        table (None when it could not be read), and the first and the newest day
        of each context source (see `tracker.display.hub.Published.context`).
    """
    published = load_published(revision, snapshot_dir())
    events = published.events
    if "drone_presence" not in events:
        events["drone_presence"] = None
    events["date"] = pd.to_datetime(events["date"])
    events["end_date"] = pd.to_datetime(events["end_date"])
    events = prepare_events(events)
    return (
        events,
        published.revision,
        published.date,
        published.failure,
        published.quality,
        published.context,
    )


CHART_CONFIG = {"scrollZoom": False}
timeline_chart = st.cache_resource(
    max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False
)(charts.timeline_chart)
points_map = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)(
    charts.points_map
)
countries_map = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)(
    charts.countries_map
)
countries_bar = st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)(
    charts.countries_bar
)
COUNTRY_ONLY_HEIGHT = 700
BARS_TOP_PX = 60
BARS_BOTTOM_PX = 37
BARS_TICK_SIZE = 12
GRID_ROW_PX = 19
GRID_TEXT_SIZE = 9


@st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)
def country_only_chart(
    counts: pd.DataFrame, colors: dict[str, str], surface: str, ink: str
) -> go.Figure:
    """Stacked bars by domain for each country, with a grid of the counts below.

    The countries run left to right, the largest total first. The height is
    fixed, so the number of countries changes only the width of each bar, and
    the rows of the grid take their share of it from the bars. Each domain row
    of the grid is in the legend group of its domain; the row "All domains" is
    in none, so it stays when a domain is hidden. The hatch key has its own
    legend, which ignores clicks.

    Args:
        counts: `CountryOnly.counts`, with at least one line.
        colors: The colour of each domain label.
        surface: The page colour, for the edges and the hatch.
        ink: The text colour, for the numbers and the names of the rows.
    """
    counts = counts.assign(
        country=counts["code"].map(country_name),
        total=counts["solid"] + counts["hatched"],
    )
    order = (
        counts.groupby("country")["total"]
        .sum()
        .reset_index()
        .sort_values(["total", "country"], ascending=[False, True], kind="stable")
    )
    names = list(order["country"])
    codes = dict(zip(counts["country"], counts["code"]))
    grid = bars_grid(counts, list(colors), [codes[name] for name in names])
    fig = go.Figure().set_subplots(rows=2, cols=1, vertical_spacing=0)
    for domain in [d for d in colors if d in set(counts["domain"])]:
        own = counts[counts["domain"] == domain].set_index("country")
        own = own[["solid", "hatched", "total"]].reindex(order["country"]).fillna(0)
        texts = [
            domain_hover(domain, str(country), int(row.solid), int(row.hatched))
            for country, row in own.iterrows()
        ]
        for part, hatched in (("solid", False), ("hatched", True)):
            marker = {
                "color": colors[domain],
                "line": {"color": surface, "width": 1},
            }
            if hatched:
                marker["pattern"] = {
                    "shape": "/",
                    "bgcolor": colors[domain],
                    "fgcolor": surface,
                }
            fig.add_bar(
                x=names,
                y=own[part].astype(int).tolist(),
                name=domain,
                legendgroup=domain,
                showlegend=not hatched,
                marker=marker,
                customdata=texts,
                hovertemplate="%{customdata}<extra></extra>",
                row=1,
                col=1,
            )
    fig.add_bar(
        x=[None],
        y=[None],
        name="Hatched: also names other countries",
        legend="legend2",
        marker={
            "color": NEUTRAL,
            "pattern": {"shape": "/", "bgcolor": NEUTRAL, "fgcolor": surface},
        },
        row=1,
        col=1,
    )
    labels = []
    for row in grid:
        label = row.name
        if row.domain is not None:
            label = f'<span style="color:{colors[row.domain]}">\u25a0</span> {label}'
        labels.append(label)
        fig.add_scatter(
            x=names,
            y=[label] * len(names),
            mode="text",
            text=row.texts,
            textfont={"size": GRID_TEXT_SIZE, "color": ink},
            name=f"{row.name}, counts",
            legendgroup=row.domain,
            showlegend=False,
            customdata=row.hovers,
            hovertemplate="%{customdata}<extra></extra>",
            row=2,
            col=1,
        )
    avail = COUNTRY_ONLY_HEIGHT - BARS_TOP_PX - BARS_BOTTOM_PX
    grid_px = GRID_ROW_PX * len(grid)
    gap_px = max(name_px(name) for name in names)
    fig.update_layout(
        barmode="stack",
        barcornerradius=3,
        xaxis={
            "categoryorder": "array",
            "categoryarray": names,
            "title": "",
            "tickangle": -90,
            "tickfont": {"size": BARS_TICK_SIZE},
            "domain": [0, 1],
        },
        yaxis={
            "type": "linear",
            "rangemode": "tozero",
            "title": "Incidents",
            "domain": [(grid_px + gap_px) / avail, 1],
        },
        xaxis2={
            "categoryorder": "array",
            "categoryarray": names,
            "matches": "x",
            "showticklabels": False,
        },
        yaxis2={
            "categoryorder": "array",
            "categoryarray": labels,
            "autorange": "reversed",
            "tickfont": {"size": GRID_TEXT_SIZE + 2, "color": ink},
            "domain": [0, grid_px / avail],
            "showgrid": False,
            "automargin": True,
        },
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        legend2={
            "orientation": "h",
            "xref": "container",
            "yref": "container",
            "x": 0,
            "y": 0,
            "yanchor": "bottom",
            "itemclick": False,
            "itemdoubleclick": False,
        },
        margin={"l": 0, "r": 30, "t": BARS_TOP_PX, "b": 0},
        height=COUNTRY_ONLY_HEIGHT,
    )
    charts.lock_zoom(fig)
    return fig


@st.cache_resource(max_entries=TABLE_CACHE_ENTRIES, show_spinner=False)
def filtered_tables(
    _events: pd.DataFrame,
    revision: str,
    today: pd.Timestamp,
    filters: Filters,
    order: list[str],
) -> Tables:
    """Compute the tables of the page for one filter state, shared by the sessions.

    The cache key is the data revision, the day, the filters and the order:
    `_events` is the table of `load_events(revision)`, so it is not hashed.

    Args:
        _events: The prepared events of the revision.
        revision: The data revision.
        today: The UTC day.
        filters: The values of the filters.
        order: The sources that the data holds, first in the source order first.

    Returns:
        The tables, from `build_tables`.
    """
    return build_tables(
        _events,
        today,
        filters,
        order,
        short_names=SOURCE_NAMES,
        shown_names=SHOWN_NAMES,
        gap_reasons=GAP_REASONS,
    )


st.set_page_config(page_title="Europe Hybrid Incidents Tracker", layout="wide")

dark = st.context.theme.type == "dark"
surface = "#0e1117" if dark else "#ffffff"
ink = "#edebe8" if dark else "#2f2d2b"
palette = DARK_PALETTE if dark else LIGHT_PALETTE
colors = {label: palette[domain] for domain, label in DOMAIN_LABELS.items()}

configured = configured_revision()
all_events, data_revision, data_date, hub_failure, quality, context = load_events(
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


def select_domain_categories():
    """Select every category of the chosen domains: runs when the Domain changes."""
    st.session_state["categories"] = [
        c for c in CATEGORIES if CATEGORY_DOMAINS[c] in st.session_state["domains"]
    ]


with st.sidebar:
    st.header("Filters")
    period_label = st.selectbox("Period", list(PERIODS), key="period")
    period_note = st.container()
    source_names = st.multiselect(
        "Sources",
        published,
        default=published,
        format_func=SHOWN_NAMES.__getitem__,
        key="sources",
    )
    domains = st.multiselect(
        "Domain",
        DOMAINS,
        default=DOMAINS,
        format_func=lambda key: DOMAIN_LABELS[key],
        on_change=select_domain_categories,
        key="domains",
    )
    category_options = [c for c in CATEGORIES if CATEGORY_DOMAINS[c] in domains]
    if "categories" not in st.session_state:
        st.session_state["categories"] = category_options
    categories = st.multiselect(
        "Category",
        category_options,
        format_func=lambda key: CATEGORY_LABELS[key],
        key="categories",
    )
    actor_options = sorted(
        {code for codes in all_events["actor_codes"] for code in codes},
        key=country_name,
    )
    actors = st.multiselect(
        "Actor",
        actor_options,
        format_func=country_name,
        placeholder="All events",
        help="A state that a source links to the event. Empty keeps every event, "
        "also those with no state named.",
        key="actors",
    )
    attributions = st.multiselect(
        "Attribution",
        ATTRIBUTIONS,
        default=ATTRIBUTIONS,
        format_func=lambda key: ATTRIBUTION_LABELS[key],
        help="Who links the event to the actor. Every level is shown by default.",
        key="attributions",
    )
    statuses = st.multiselect(
        "Event status",
        EVENT_STATUSES,
        default=["confirmed", "unconfirmed"],
        format_func=lambda key: EVENT_STATUS_LABELS[key],
        help=(
            "Dismissed events (a source or an authority denies that the "
            "incident happened) are hidden by default."
        ),
        key="statuses",
    )
    country_options = sorted(
        {code for codes in all_events["country_codes"] for code in codes if code},
        key=country_name,
    )
    countries = st.multiselect(
        "Countries",
        country_options,
        format_func=country_name,
        placeholder="All countries",
        key="countries",
    )

today = utc_today()
days = PERIODS[period_label]
filters = Filters.of(
    days=days,
    sources=source_names,
    domains=domains,
    categories=categories,
    statuses=statuses,
    attributions=attributions,
    actors=actors,
    countries=countries,
)
tables = filtered_tables(all_events, data_revision, today, filters, list(published))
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
    stop_text(stop, SHOWN_NAMES[stop.source], SOURCES[stop.source].gap_reason)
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

weekly = is_weekly(days)
st.divider()
st.subheader(f"Events per {'week' if weekly else 'month'}")
marks = tuple(
    (SOURCES[stop.source].short_name, stop_mark(stop.last_day, weekly))
    for stop in tables.stops
    if stop.shown
)
st.plotly_chart(
    timeline_chart(tables.shown.timeline, colors, weekly, surface, marks),
    config=CHART_CONFIG,
)
timeline_text = timeline_notes(stop_texts, left_out_note(tables.shown.left_out, weekly))
chart_note(timeline_text.visible)
chart_blocks(timeline_text)

st.divider()
st.subheader("Where")
located = lines.dropna(subset=["lat", "lon"])
coverage = coordinate_coverage(listed)
split = where_split(lines)
without_names = ", ".join(SHOWN_NAMES[name] for name in coverage.sources_without)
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
    stacked = int(located.duplicated(["lat", "lon"], keep=False).sum())
    st.plotly_chart(points_map(located, in_domain, colors, dark), config=CHART_CONFIG)
    chart_blocks(
        map_notes(
            stacked,
            [SHOWN_NAMES[name] for name in coverage.sources_with],
            [SHOWN_NAMES[name] for name in coverage.sources_without],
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
                country_only_chart(bars.counts, colors, surface, ink),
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
st.plotly_chart(countries_map(by_country, dark), config=CHART_CONFIG)
chart_note(
    "Incidents per country, states of the European list only. An incident "
    "counts once in each country that one of its sources gives it."
)
st.markdown("#### Most affected countries (top 15, ties kept)")
st.plotly_chart(countries_bar(by_country), config=CHART_CONFIG)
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
                SOURCE_NAMES[name], display_text="Open"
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
