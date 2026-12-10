"""Figures of the dashboard, as plain functions of data frames.

Each builder takes the frames that it draws and the `Theme` of the page, and
returns a Plotly figure. The page caches the figures, so the builders import no
Streamlit.
"""

from dataclasses import dataclass

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from tracker.display.labels import (
    DARK_PALETTE,
    DOMAIN_LABELS,
    LIGHT_PALETTE,
    NEUTRAL,
    country_name,
)
from tracker.display.views import bars_grid, domain_hover, name_px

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

EUROPE_CENTER = {"lat": 53, "lon": 14}

POINT_SOURCES = {
    "exact": "Coordinates from the source",
    "place": "Town centre (GeoNames) of the place that the source names",
}

STOP_COLOR = NEUTRAL
STOP_LABEL_STEP = 0.08
BAR_FILL = 0.8
TOP_COUNTRIES = 15
BAR_RIGHT_PX = 30
COUNTRY_ONLY_HEIGHT = 700
BARS_TOP_PX = 60
BARS_BOTTOM_PX = 37
BARS_TICK_SIZE = 12
GRID_ROW_PX = 19
GRID_TEXT_SIZE = 9


@dataclass(frozen=True)
class Theme:
    """The colours of one page theme.

    The value is hashable and equal for equal colours, so two sessions in the
    same theme share the cached figures. `domains` holds the label and the colour
    of each domain, in the order of the legends; `land` and `border` colour the
    countries map; `surface` is the page colour and `ink` the text colour.
    """

    dark: bool
    surface: str
    ink: str
    land: str
    border: str
    domains: tuple[tuple[str, str], ...]

    @property
    def colors(self) -> dict[str, str]:
        """The colour of each domain label."""
        return dict(self.domains)


def theme_of(dark: bool) -> Theme:
    """The theme of the page.

    Args:
        dark: True for the dark theme, False for the light one.
    """
    palette = DARK_PALETTE if dark else LIGHT_PALETTE
    return Theme(
        dark=dark,
        surface="#0e1117" if dark else "#ffffff",
        ink="#edebe8" if dark else "#2f2d2b",
        land="#262730" if dark else "#f0efec",
        border="#555555" if dark else "#c3c2b7",
        domains=tuple(
            (label, palette[domain]) for domain, label in DOMAIN_LABELS.items()
        ),
    )


def set_layout(
    fig: go.Figure, *, right: int = 0, top: int = 10, legend_y: float | None = None
) -> None:
    """Sets the margins of a figure and, when asked, its horizontal legend.

    Args:
        fig: The figure to change, in place.
        right: The right margin, in pixels.
        top: The top margin, in pixels.
        legend_y: The height of the legend above the plot, as a share of the plot.
            None leaves the legend as it is.
    """
    fig.update_layout(margin={"l": 0, "r": right, "t": top, "b": 0})
    if legend_y is not None:
        fig.update_layout(
            legend={"orientation": "h", "yanchor": "bottom", "y": legend_y, "x": 0}
        )


def lock_zoom(fig: go.Figure) -> None:
    """Turns off drag and zoom on a 2D figure, so a swipe over it scrolls the page.

    Args:
        fig: The figure to lock, changed in place.
    """
    fig.update_layout(dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)


def timeline_chart(
    in_domain: pd.DataFrame,
    theme: Theme,
    weekly: bool,
    marks: tuple[tuple[str, pd.Timestamp], ...],
) -> go.Figure:
    """Incidents per week or month of their date, once in each of their domains.

    Args:
        in_domain: The incidents to draw, once in each of their domains.
        theme: The colours of the page.
        weekly: True for weekly bins, False for monthly bins.
        marks: The short name and the date of each line that shows where a frozen
            source stops. The lines change no bar.
    """
    colors = theme.colors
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
        marker_line_color=theme.surface, marker_line_width=1, width=BAR_FILL * bin_ms
    )
    fig.update_layout(
        barcornerradius=3,
        height=420,
    )
    set_layout(fig, legend_y=1.02)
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


def points_map(
    located: pd.DataFrame, in_domain: pd.DataFrame, theme: Theme
) -> go.Figure:
    """One marker for each incident and domain of its passing rows, at its place."""
    colors = theme.colors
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
        map_style="carto-darkmatter" if theme.dark else "carto-positron",
        height=560,
    )
    fig.update_traces(marker_size=9)
    set_layout(fig, legend_y=1.01)
    return fig


def countries_map(counts: pd.DataFrame, theme: Theme) -> go.Figure:
    """The world map that colours each country by its number of events."""
    fig = px.choropleth(
        counts.dropna(subset=["iso3"]),
        locations="iso3",
        color="events",
        hover_name="country",
        hover_data={"iso3": False},
        scope="europe",
        # On a dark background the low end must be the dark one.
        color_continuous_scale=BLUE_RAMP[::-1] if theme.dark else BLUE_RAMP,
        labels={"events": "Events"},
        height=560,
    )
    fig.update_geos(
        bgcolor="rgba(0,0,0,0)",
        showframe=False,
        showcoastlines=False,
        landcolor=theme.land,
        countrycolor=theme.border,
        lataxis_range=[34, 72],
        lonaxis_range=[-25, 45],
    )
    fig.update_layout(dragmode=False)
    set_layout(fig)
    return fig


def countries_bar(counts: pd.DataFrame) -> go.Figure:
    """The bar chart of the countries with the most events, ties kept.

    Args:
        counts: The events of each country.

    Returns:
        The bars of the `TOP_COUNTRIES` countries with the most events.
    """
    top = counts.nlargest(TOP_COUNTRIES, "events", keep="all")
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
        height=30 * len(top) + 60,
    )
    set_layout(fig, right=BAR_RIGHT_PX)
    lock_zoom(fig)
    return fig


def country_only_chart(counts: pd.DataFrame, theme: Theme) -> go.Figure:
    """Stacked bars by domain for each country, with a grid of the counts below.

    The countries run left to right, the largest total first. The height is
    fixed, so the number of countries changes only the width of each bar, and
    the rows of the grid take their share of it from the bars. Each domain row
    of the grid is in the legend group of its domain; the row "All domains" is
    in none, so it stays when a domain is hidden. The hatch key has its own
    legend, which ignores clicks.

    Args:
        counts: `CountryOnly.counts`, with at least one line.
        theme: The colours of the page.

    Returns:
        The figure.

    Raises:
        KeyError: A domain of `counts` has no colour in the theme.
    """
    colors = theme.colors
    surface = theme.surface
    ink = theme.ink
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
    present = set(counts["domain"])
    missing = sorted(present - set(colors))
    if missing:
        raise KeyError(f"No colour for the domains {missing}")
    domains = [d for d in colors if d in present]
    grid = bars_grid(counts, domains, [codes[name] for name in names])
    fig = go.Figure().set_subplots(rows=2, cols=1, vertical_spacing=0)
    for domain in domains:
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
        height=COUNTRY_ONLY_HEIGHT,
    )
    set_layout(fig, right=BAR_RIGHT_PX, top=BARS_TOP_PX, legend_y=1.02)
    lock_zoom(fig)
    return fig
