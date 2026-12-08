"""Dashboard: maps and charts of the unified hybrid-incident dataset.

Run from the repository root: streamlit run src/streamlit_app.py
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from tracker.clock import utc_today
from tracker.display.hub import (
    REPO_ID,
    UNREACHABLE,
    configured_revision,
    load_published,
    snapshot_dir,
)
from tracker.display.views import (
    ChartNotes,
    CountryOnly,
    Filters,
    SourceStop,
    bars_grid,
    bars_min_width,
    coordinate_coverage,
    count_by_country,
    country_name,
    country_only,
    country_only_caption,
    domain_hover,
    incident_lines,
    is_weekly,
    left_out_note,
    map_notes,
    memberships,
    month_note,
    no_country_line,
    no_country_places,
    no_country_title,
    official_by_actor,
    outside_note,
    passing_rows,
    published_sources,
    recent_counts,
    scope_rows,
    shown_name,
    source_stops,
    sources_table,
    split_by_scope,
    split_line,
    split_timeline,
    stop_mark,
    stop_text,
    tile_helps,
    timeline_notes,
    where_split,
    with_clusters,
    with_code_lists,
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

DOMAIN_LABELS = {
    "air": "Air",
    "sabotage": "Sabotage",
    "violence": "Violence",
    "maritime": "Maritime",
    "cyber": "Cyber",
    "information": "Information",
    "espionage": "Espionage",
    "other": "Other",
}

CATEGORY_LABELS = {
    "drone_overflight": "Drone overflight",
    "airport_disruption": "Airport disruption",
    "airspace_incursion": "Airspace incursion",
    "airspace_disruption": "Airspace disruption",
    "sabotage": "Sabotage",
    "arson": "Arson",
    "bomb_or_threat": "Bomb or threat",
    "assassination": "Assassination",
    "cable_or_pipeline_damage": "Cable or pipeline damage",
    "vessel_incident": "Vessel incident",
    "service_disruption": "Service disruption",
    "intrusion": "Intrusion",
    "data_theft_or_leak": "Data theft or leak",
    "influence_operation": "Influence operation",
    "symbolic_vandalism": "Symbolic vandalism",
    "reconnaissance": "Reconnaissance",
    "instrumentalised_migration": "Instrumentalised migration",
    "unclassified": "Unclassified",
}
EVENT_STATUS_LABELS = {
    "confirmed": "Confirmed",
    "unconfirmed": "Reported, not confirmed",
    "dismissed": "Dismissed by the source",
}
DRONE_PRESENCE_LABELS = {
    "confirmed": "Confirmed",
    "not_confirmed": "Not confirmed",
    "not_substantiated": "Not substantiated",
    "ruled_out": "Ruled out",
}
ATTRIBUTION_LABELS = {
    "official": "Attributed by an authority",
    "assessed": "Assessed by the source's analysts",
    "claimed": "Claimed by a group",
    "none": "No attribution in the source",
}
PERIODS = {
    "All time": None,
    "Last 12 months": 365,
    "Last 90 days": 90,
    "Last 30 days": 30,
}

# One fixed colour per domain, in DOMAIN_LABELS order, checked for colour-blind
# separation on each theme. "Other" stays neutral grey.
LIGHT_COLORS = [
    "#0072b2",
    "#d55e00",
    "#7a1f5c",
    "#56b4e9",
    "#00634a",
    "#c99700",
    "#e58fc0",
    "#898781",
]
DARK_COLORS = [
    "#2f7fd0",
    "#e8742a",
    "#b0558f",
    "#8fd0f5",
    "#3fd0a0",
    "#f0c040",
    "#f0a0c8",
    "#898781",
]
# Single-hue ramp for magnitudes, from few to many on a light background.
BLUE_RAMP = [
    "#cde2fb",
    "#9ec5f4",
    "#6da7ec",
    "#3987e5",
    "#256abf",
    "#184f95",
    "#0d366b",
]

# Figures that the sessions share, keyed by all their inputs: the cache is bounded
# because the host has 512 MB.
FIGURE_CACHE_ENTRIES = 64

# Tables that the sessions share, one for each filter state: bounded for the same reason.
TABLE_CACHE_ENTRIES = 32

EUROPE_CENTER = {"lat": 53, "lon": 14}

POINT_SOURCES = {
    "exact": "Coordinates from the source",
    "place": "Town centre (GeoNames) of the place that the source names",
}

SOURCE_NAMES = {name: source.short_name for name, source in SOURCES.items()}
SHOWN_NAMES = {
    name: shown_name(source.short_name, source.title)
    for name, source in SOURCES.items()
}
# What the table of each context source holds, for the note under the Sources table.
CONTEXT_HOLDS = {"stanford": "GNSS interference by day"}
# The fields of one source: a line shows each of them for each source.
LINE_FIELDS = [
    "domain_label",
    "category_label",
    "status_label",
    "drone_presence_label",
    "attribution_label",
    "actor_names",
    "attributed_by_label",
    "country_names",
]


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
    events["domain_label"] = events["domain"].map(DOMAIN_LABELS)
    events["category_label"] = events["category"].map(CATEGORY_LABELS)
    events["attribution_label"] = events["attribution"].map(ATTRIBUTION_LABELS)
    events["status_label"] = events["event_status"].map(EVENT_STATUS_LABELS)
    events["drone_presence_label"] = (
        events["drone_presence"].map(DRONE_PRESENCE_LABELS).fillna("")
    )
    events["attributed_by_label"] = events["attributed_by"].fillna("")
    events["actor_names"] = (
        events["actors"]
        .fillna("")
        .map(
            lambda cell: ", ".join(
                country_name(code) for code in cell.split(";") if code
            )
        )
    )
    events = with_code_lists(with_clusters(events))
    events["country_names"] = events["country_codes"].map(
        lambda codes: ", ".join(country_name(code) for code in codes)
    )
    return (
        events,
        published.revision,
        published.date,
        published.failure,
        published.quality,
        published.context,
    )


COUNTRIES_HELP = (
    "States of the European list of the data scope (43 states) that the "
    "selected incidents name."
)


CHART_CONFIG = {"scrollZoom": False}
STOP_COLOR = "#898781"
STOP_LABEL_STEP = 0.08
BAR_FILL = 0.8
COUNTRY_ONLY_HEIGHT = 700
BARS_TOP_PX = 60
BARS_BOTTOM_PX = 37
BARS_NAME_PAD_PX = 20
BARS_TICK_SIZE = 12
GRID_ROW_PX = 19
GRID_TEXT_SIZE = 9


def lock_zoom(fig: go.Figure) -> None:
    """Turns off drag and zoom on a 2D figure, so a swipe over it scrolls the page.

    Args:
        fig: The figure to lock, changed in place.
    """
    fig.update_layout(dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)


def name_px(name: str) -> int:
    """The length in pixels of a country name turned 90 degrees at size 12.

    It is an estimate from the width of each kind of letter, a little above the
    length that Chromium draws, so the name does not touch the grid.
    """
    width = 0.0
    for char in name:
        if char == " ":
            width += 2.9
        elif char in "()ijltfr":
            width += 3.5
        elif char.isupper():
            width += 7.5
        else:
            width += 5.8
    return round(width) + BARS_NAME_PAD_PX


@st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)
def timeline_chart(
    in_domain: pd.DataFrame,
    colors: dict[str, str],
    weekly: bool,
    surface: str,
    marks: tuple[tuple[str, pd.Timestamp], ...],
) -> go.Figure:
    """Incidents per week or month of their date, once in each of their domains.

    Args:
        in_domain: The incidents to draw, once in each of their domains.
        colors: The colour of each domain.
        weekly: True for weekly bins, False for monthly bins.
        surface: The background colour of the page.
        marks: The short name and the date of each line that shows where a frozen
            source stops. The lines change no bar.
    """
    bin_ms = (7 if weekly else 28) * 86_400_000
    period = in_domain["line_date"].dt.to_period("W" if weekly else "M").dt.start_time
    counts = (
        in_domain.groupby([period.rename("period"), "value"])
        .size()
        .reset_index(name="events")
    )
    fig = px.bar(
        counts,
        x="period",
        y="events",
        color="value",
        category_orders={"value": list(colors)},
        color_discrete_map=colors,
        labels={"period": "", "events": "Events", "value": ""},
    )
    fig.update_traces(
        marker_line_color=surface, marker_line_width=1, width=BAR_FILL * bin_ms
    )
    fig.update_layout(
        barcornerradius=3,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        margin={"l": 0, "r": 0, "t": 10, "b": 0},
        height=420,
    )
    for place, (name, day) in enumerate(marks):
        fig.add_shape(
            type="line",
            x0=day,
            x1=day,
            y0=0,
            y1=1,
            yref="paper",
            line={"color": STOP_COLOR, "width": 2, "dash": "dash"},
        )
        fig.add_annotation(
            x=day,
            y=1 - STOP_LABEL_STEP * place,
            yref="paper",
            text=f"{name} ends",
            showarrow=False,
            xanchor="left",
            yanchor="top",
            xshift=4,
        )
    lock_zoom(fig)
    return fig


@st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)
def points_map(
    located: pd.DataFrame, in_domain: pd.DataFrame, colors: dict[str, str], dark: bool
) -> go.Figure:
    """One marker for each incident and domain of its passing rows, at its place."""
    located = located.assign(
        day=located["date"].dt.strftime("%Y-%m-%d"),
        here=located.groupby(["lat", "lon"])["lat"].transform("size"),
        point=located["geo_precision"].map(POINT_SOURCES).fillna(""),
    ).merge(
        in_domain[["cluster_id", "value"]].rename(columns={"value": "marker_domain"}),
        on="cluster_id",
    )
    fig = px.scatter_map(
        located,
        lat="lat",
        lon="lon",
        color="marker_domain",
        hover_name="title",
        hover_data={
            "day": True,
            "place": True,
            "category_label": True,
            "drone_presence_label": True,
            "attribution_label": True,
            "attributed_by_label": True,
            "actor_names": True,
            "here": True,
            "point": True,
            "lat": False,
            "lon": False,
            "marker_domain": False,
        },
        category_orders={"marker_domain": list(colors)},
        color_discrete_map=colors,
        labels={
            "marker_domain": "",
            "day": "Date",
            "place": "Place",
            "category_label": "Category",
            "drone_presence_label": "Drone presence",
            "attribution_label": "Attribution",
            "attributed_by_label": "Attributed by",
            "actor_names": "Actors",
            "here": "Events here",
            "point": "Point",
        },
        opacity=0.75,
        zoom=2.7,
        center=EUROPE_CENTER,
        map_style="carto-darkmatter" if dark else "carto-positron",
        height=560,
    )
    fig.update_traces(marker_size=9)
    fig.update_layout(
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "x": 0},
        margin={"l": 0, "r": 0, "t": 10, "b": 0},
    )
    return fig


@st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)
def countries_map(counts: pd.DataFrame, dark: bool) -> go.Figure:
    """The world map that colours each country by its number of events."""
    fig = px.choropleth(
        counts.dropna(subset=["iso3"]),
        locations="iso3",
        color="events",
        hover_name="country",
        hover_data={"iso3": False},
        scope="europe",
        # On a dark background the low end must be the dark one.
        color_continuous_scale=BLUE_RAMP[::-1] if dark else BLUE_RAMP,
        labels={"events": "Events"},
        height=560,
    )
    fig.update_geos(
        bgcolor="rgba(0,0,0,0)",
        showframe=False,
        showcoastlines=False,
        landcolor="#262730" if dark else "#f0efec",
        countrycolor="#555555" if dark else "#c3c2b7",
        lataxis_range=[34, 72],
        lonaxis_range=[-25, 45],
    )
    fig.update_layout(margin={"l": 0, "r": 0, "t": 10, "b": 0}, dragmode=False)
    return fig


@st.cache_resource(max_entries=FIGURE_CACHE_ENTRIES, show_spinner=False)
def countries_bar(counts: pd.DataFrame) -> go.Figure:
    """The bar chart of the 15 countries with the most events, ties kept."""
    top = counts.nlargest(15, "events", keep="all")
    fig = px.bar(
        top,
        x="events",
        y="country",
        orientation="h",
        text="events",
        labels={"events": "Events", "country": ""},
    )
    fig.update_traces(
        marker_color=BLUE_RAMP[3], textposition="outside", cliponaxis=False
    )
    fig.update_layout(
        barcornerradius=3,
        yaxis={"autorange": "reversed"},
        margin={"l": 0, "r": 30, "t": 10, "b": 0},
        height=30 * len(top) + 60,
    )
    lock_zoom(fig)
    return fig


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
            domain_hover(domain, country, int(row.solid), int(row.hatched))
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
            "color": STOP_COLOR,
            "pattern": {"shape": "/", "bgcolor": STOP_COLOR, "fgcolor": surface},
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
    lock_zoom(fig)
    return fig


@dataclass(frozen=True)
class Shown:
    """The tables of one filter state when at least one event passes."""

    rows: pd.DataFrame
    lines: pd.DataFrame
    listed: pd.DataFrame
    in_domain: pd.DataFrame
    timeline: pd.DataFrame
    timeline_note: str
    by_country: pd.DataFrame
    official: dict[str, int]
    countries_help: str
    last_30: int
    previous_30: int
    bars: CountryOnly


@dataclass(frozen=True)
class Tables:
    """What the page shows for one filter state: shared by the sessions, read only."""

    month_note: str
    stops: list[SourceStop]
    shown: Shown | None


@st.cache_resource(max_entries=TABLE_CACHE_ENTRIES, show_spinner=False)
def filtered_tables(
    _events: pd.DataFrame,
    revision: str,
    today: pd.Timestamp,
    filters: Filters,
    order: list[str],
) -> Tables:
    """Compute the tables of the page for one filter state.

    The cache key is the data revision, the day and the filters: `_events` is
    the table of `load_events(revision)`, so it is not hashed. The result is
    shared by all sessions and is never changed after it is built: the link
    columns are added here, before the tables are cached.

    Args:
        _events: The prepared events of the revision.
        revision: The data revision.
        today: The UTC day: the period filter and the "Last 30 days" figure depend
            on it.
        filters: The values of the filters.
        order: The sources that the data holds, first in the source order first.

    Returns:
        The tables, with `shown` None when no event passes.
    """
    scope = scope_rows(_events, sources=filters.sources, order=order)
    # Every filter except the period: used for the "last 30 days" figure.
    passing = passing_rows(
        scope,
        domains=filters.domains,
        categories=filters.categories,
        statuses=filters.statuses,
        attributions=filters.attributions,
        actors=filters.actors,
        countries=filters.countries,
    )
    delayed = [name for name in order if SOURCES[name].gap_reason]
    month_lines = incident_lines(scope, passing, fields=[], names=SOURCE_NAMES)
    month = month_note(month_lines, filters.days, SHOWN_NAMES)
    stops = source_stops(
        _events,
        passing,
        reasons={name: SOURCES[name].gap_reason for name in order},
        today=today,
        days=filters.days,
    )
    rows = (
        passing
        if filters.days is None
        else passing[passing["line_date"] > today - pd.Timedelta(days=filters.days)]
    )
    if rows.empty:
        return Tables(month, stops, None)
    lines = incident_lines(
        scope, rows, fields=LINE_FIELDS, names=SOURCE_NAMES
    ).sort_values("date", ascending=False, kind="stable")
    listed = scope[scope["cluster_id"].isin(lines["cluster_id"])]
    for name in [name for name in order if name in filters.sources]:
        own = listed[listed["source"] == name].drop_duplicates("cluster_id")
        links = own.set_index("cluster_id")["url"].to_dict()
        lines[f"link_{name}"] = [
            links.get(cluster, "") for cluster in lines["cluster_id"]
        ]
    in_list, outside = split_by_scope(
        memberships(rows, "country_codes"), filters.countries
    )
    by_country = count_by_country(in_list)
    countries_help = (
        f"{COUNTRIES_HELP} {outside_note(outside, filters.countries, by_country.empty)}"
    ).strip()
    last_30, previous_30 = recent_counts(passing, delayed, today)
    in_domain = memberships(rows, "domain_label")
    weekly = is_weekly(filters.days)
    timeline, left_out = split_timeline(in_domain, weekly)
    shown = Shown(
        rows=rows,
        lines=lines,
        listed=listed,
        in_domain=in_domain,
        timeline=timeline,
        timeline_note=left_out_note(left_out, weekly),
        by_country=by_country,
        official=official_by_actor(rows),
        countries_help=countries_help,
        last_30=last_30,
        previous_30=previous_30,
        bars=country_only(rows, lines, filters.countries),
    )
    return Tables(month, stops, shown)


st.set_page_config(page_title="Europe Hybrid Incidents Tracker", layout="wide")

dark = st.context.theme.type == "dark"
surface = "#0e1117" if dark else "#ffffff"
ink = "#edebe8" if dark else "#2f2d2b"
colors = dict(zip(DOMAIN_LABELS.values(), DARK_COLORS if dark else LIGHT_COLORS))

all_events, data_revision, data_date, hub_failure, quality, context = load_events(
    configured_revision()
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
tables = filtered_tables(
    all_events,
    data_revision,
    today,
    Filters.of(
        days=days,
        sources=source_names,
        domains=domains,
        categories=categories,
        statuses=statuses,
        attributions=attributions,
        actors=actors,
        countries=countries,
    ),
    list(published),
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
link_sources = [name for name in published if name in source_names]
countries_help = tables.shown.countries_help
last_30, previous_30 = tables.shown.last_30, tables.shown.previous_30


tiles = st.container(horizontal=True)
delayed_names = [
    SOURCES[name].short_name
    for name in published
    if name in source_names and SOURCES[name].gap_reason
]
tile_help = tile_helps(
    countries_help,
    delayed_names,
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
    int(rows.loc[rows["attribution"] == "official", "cluster_id"].nunique()),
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
timeline_text = timeline_notes(stop_texts, tables.shown.timeline_note)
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


def count_title(count: int, text: str) -> str:
    """The level 4 heading of a chart: the count, "incident(s)", then the text."""
    return f"#### {count:,} {'incident' if count == 1 else 'incidents'} {text}"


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
    f"{SOURCES[name].short_name} holds {CONTEXT_HOLDS[name]}, no incidents: its "
    "Events cell is blank."
    for name in listed_sources
    if SOURCES[name].table == "context"
]
if context_notes:
    st.caption(" ".join(context_notes))
st.caption(
    " ".join(
        f"{SOURCES[name].citation} {SOURCES[name].licence}." for name in listed_sources
    )
)
revision_note = f"revision {data_revision[:7]}" + (
    f" of {data_date}" if data_date else ""
)
if hub_failure:
    cause = (
        "The Hub could not be reached"
        if hub_failure == UNREACHABLE
        else f"The data could not be read at revision {configured_revision()}"
    )
    st.markdown(
        f"{cause}: showing the snapshot bundled with the app "
        f"({revision_note}). The data may be older than the published tables."
    )
else:
    st.caption(f"Data: {REPO_ID} on Hugging Face, {revision_note}.")
