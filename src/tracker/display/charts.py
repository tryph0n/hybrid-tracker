"""Figures of the dashboard, as plain functions of data frames.

Each builder takes the frames that it draws and the `Theme` of the page, and
returns a Plotly figure. The page caches the figures, so the builders import no
Streamlit.
"""

import html
import math
import textwrap
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.colors import sample_colorscale

from tracker.display import formats, gnss_coarse, gnss_look, gnss_style, i18n
from tracker.display.chart_tables import (
    country_order,
    domain_counts,
    timeline_counts,
)
from tracker.display.colours import rgba
from tracker.display.country_map import (
    FEATURE_KEY,
    RESOLUTION,
    SCOPE,
    Box,
    read_outline_folder,
    read_table,
    union,
)
from tracker.display.i18n import gettext, lazy_gettext
from tracker.display.labels import (
    DARK_PALETTE,
    DOMAIN_LABELS,
    FIELD_LABELS,
    LIGHT_PALETTE,
    NEUTRAL,
    translated,
)
from tracker.display.views import (
    Place,
    bin_start,
    bin_starts,
    country_bars,
    country_hover,
    date_text,
    domain_hover,
    domain_pivot,
    field_text,
    partial_first_bin_date,
    places,
)

# Single-hue ramps for magnitudes, from few to many incidents.
LIGHT_RAMP = [
    "#98B8CC",
    "#779FB9",
    "#5A86A5",
    "#406D8F",
    "#2D5576",
    "#223E57",
    "#192837",
]
DARK_RAMP = [
    "#0d366b",
    "#184f95",
    "#256abf",
    "#3987e5",
    "#6da7ec",
    "#9ec5f4",
    "#cde2fb",
]

CLASS_LOWER_LIMITS = (1, 10, 25, 50, 100)
"""The lowest count of each class of the countries map, from the first to the last.

The limits about double at each step, because a few states count far more incidents
than the others. The map and its key read this one constant.
"""

CLASS_LABELS = ("1-9", "10-24", "25-49", "50-99", "100+")


def count_class(count: int) -> int:
    """Give the class of a count of incidents, from 0 (the lowest) to 4.

    Args:
        count: The incidents of one counted state, at least 1.
    """
    return sum(count >= limit for limit in CLASS_LOWER_LIMITS) - 1


def class_colorscale(ramp: list[str]) -> list[list[Any]]:
    """Give a colour scale of flat classes, with two stops at each limit.

    The colour of each class is the ramp at 0, 0.25, 0.5, 0.75 and 1. Plotly blends
    the colours between two stops, so a class has a stop at its start and one at
    its end.

    Args:
        ramp: The colours of a theme ramp, from few to many incidents.
    """
    classes = len(CLASS_LOWER_LIMITS)
    colours = sample_colorscale(
        ramp, [index / (classes - 1) for index in range(classes)]
    )
    scale: list[list[Any]] = []
    for index, colour in enumerate(colours):
        scale.append([index / classes, colour])
        scale.append([(index + 1) / classes, colour])
    return scale


EUROPE_CENTER = {"lat": 53, "lon": 14}

MARKER_OPACITY = 0.85
CLUSTER_MAX_ZOOM = 5
"""The last zoom at which close points of one colour join into a numbered disc."""

LIGHT_CLUSTER_OPACITY = 0.55
DARK_CLUSTER_OPACITY = 1
"""The opacity of a group disc: its number is black, so the opacity sets the contrast."""

SINGLE_MARKER_PX = 9
NUMBER_MARKER_PX = 14
HOVER_WIDTH = 40
HOVER_INCIDENTS = 5

COUNTRY_MAP = read_table()
COUNTRY_BOXES: dict[str, Box] = {
    code: (box[0], box[1], box[2], box[3]) for code, box in COUNTRY_MAP["boxes"].items()
}
PARTS_NOT_ON_THE_COUNTRIES_MAP: dict[str, Box] = {
    "CY": (32.7, 35.0, 34.6, 35.7),
    "ES": (-18.2, 27.6, -13.3, 29.5),
}
"""For a country, a part outside its box that the countries map does not draw: the north
of Cyprus, a separate shape of the source, and the Canary Islands."""

# West, south, east, north: the lon/lat ranges of the countries map.
MAP_RANGES: Box = (
    COUNTRY_MAP["ranges"][0],
    COUNTRY_MAP["ranges"][1],
    COUNTRY_MAP["ranges"][2],
    COUNTRY_MAP["ranges"][3],
)
MAP_ROTATION = 15
# plotly.js pads a fit so that the data fill 90% of the range (measured in a render).
MAP_PADDING = 1 / 18
EDGE_SAMPLES = 20

POINT_SOURCES = {
    "exact": lazy_gettext("Coordinates from the source"),
    "place": lazy_gettext("Town centre (GeoNames) of the place that the source names"),
}

STOP_COLOR = NEUTRAL
STOP_LABEL_STEP = 0.08
OPEN_BIN_OPACITY = 0.5
BAR_FILL = 0.8
DOMAIN_BARGAP = 0.45

BUTTON_BAR_PX = 28
"""The strip at the top of each figure where plotly.js draws its button bar.

plotly.js puts the bar 2 px under the top edge, over what is there, and a touch
screen always shows it. The legend and the plot start under the strip.
"""

LEGEND_LINE_PX = 32
"""The room of a legend of one line above the plot. A legend of more lines takes its
other lines from the plot."""

BUTTON_COLOR = NEUTRAL
"""The colour of the chart buttons, in each state and in both themes.

It reaches 3:1 on both page colours (WCAG 2.2, 1.4.11). A colour of the theme would not
hold: an open dashboard page keeps its figures when the browser changes theme, and
plotly.js keeps the colours of the first draw for a button that the pointer has left.
"""

BARS_BOTTOM_PX = 70
BAR_ROW_PX = 28
BAR_TOTAL_DIGIT_PX = 8


@dataclass(frozen=True)
class Theme:
    """The colours of one page theme.

    The value is hashable and equal for equal colours, so two sessions in the
    same theme and language share the cached figures. `domains` holds the label, in
    the language of the session, and the colour of each domain, in the order of the
    legends; `border` colours the countries map; `surface` is the page colour and
    `ink` the text colour.
    """

    dark: bool
    surface: str
    ink: str
    border: str
    domains: tuple[tuple[str, str], ...]

    @property
    def colors(self) -> dict[str, str]:
        """The colour of each domain label."""
        return dict(self.domains)


def theme_of(dark: bool, surface: str, ink: str, border: str) -> Theme:
    """The theme of the page.

    Args:
        dark: True for the dark theme, False for the light one.
        surface: The page colour.
        ink: The text colour.
        border: The border colour, also that of the map borders.
    """
    palette = DARK_PALETTE if dark else LIGHT_PALETTE
    return Theme(
        dark=dark,
        surface=surface,
        ink=ink,
        border=border,
        domains=tuple(
            (label, palette[domain])
            for domain, label in translated(DOMAIN_LABELS).items()
        ),
    )


def set_layout(
    fig: go.Figure, *, height: int, right: int = 0, legend: bool = False
) -> None:
    """Set the height and the margins of a figure, its buttons and, when asked, its legend.

    The button bar has a strip of its own at the top of the figure, so it covers no
    text at any width or language. The legend starts under the strip and pushes the
    plot down by its real height.

    Args:
        fig: The figure to change, in place.
        height: The height of the plot and of what is under it, in pixels. The strip
            of the buttons and one line of legend come on top of it.
        right: The right margin, in pixels.
        legend: Draw a horizontal legend above the plot.
    """
    top = BUTTON_BAR_PX + (LEGEND_LINE_PX if legend else 0)
    fig.update_layout(
        height=top + height,
        margin={"l": 0, "r": right, "t": top, "b": 0},
        modebar={"color": BUTTON_COLOR, "activecolor": BUTTON_COLOR},
    )
    if legend:
        fig.update_layout(
            legend={
                "orientation": "h",
                "x": 0,
                "yref": "container",
                "y": 1 - BUTTON_BAR_PX / (top + height),
                "yanchor": "top",
            }
        )


PLOTLY_TEXTS = {
    "Download plot as a PNG": lazy_gettext("Download plot as a PNG"),
    "Pan": lazy_gettext("Pan"),
    "Zoom in": lazy_gettext("Zoom in"),
    "Zoom out": lazy_gettext("Zoom out"),
    "Reset view": lazy_gettext("Reset view"),
    "Reset": lazy_gettext("Reset"),
    "Produced with Plotly.js": lazy_gettext("Produced with Plotly.js"),
    "Double-click on legend to isolate one trace": lazy_gettext(
        "Double-click on legend to isolate one trace"
    ),
    "Preparing image - this may take a few seconds": lazy_gettext(
        "Preparing image - this may take a few seconds"
    ),
    "Image download succeeded": lazy_gettext("Image download succeeded"),
    "Sorry, there was a problem downloading your image!": lazy_gettext(
        "Sorry, there was a problem downloading your image!"
    ),
}
"""The texts that plotly.js shows on the charts, each under its own English text as key.

They are the names of the buttons, the name of the logo (front page only, because
Streamlit hides the logo), the notice of the legend and the notices of the download.
plotly.js shows the English key when it finds no text, with no error, so a key must be
word for word the one in the plotly.js file (`tests/test_chart_config.py` checks it).
"""


CHART_BUTTONS_REMOVED = ["sendChartToCloud", "select2d", "lasso2d"]
"""The buttons that a chart drawn without `st.plotly_chart` does not show, by their plotly.js names.

They are the charts of the front page and the points map of the dashboard.
`sendChartToCloud` uploads the chart to Plotly Cloud, a service that the Data and
privacy page does not name. `select2d` and `lasso2d` draw a selection, which no page
uses and which has no keyboard form. `st.plotly_chart` hides these buttons by itself.
"""


def chart_config() -> dict[str, Any]:
    """Return the Plotly config of each chart, in the language of the page.

    An English page gets no locale. Another language gets the month and day names
    and the number marks of `tracker.display.formats`, and the texts of
    `PLOTLY_TEXTS` (the buttons and the notices), as the `locales` setting of
    plotly.js. Plotly takes the default `separators` of a figure from the marks, so
    no figure sets them. The config goes in the call, not in the cached figure,
    because the cache gives one figure to the sessions of every language.

    Returns:
        A new dict for the `config` of `st.plotly_chart` or of `Figure.to_html`.
    """
    config: dict[str, Any] = {"scrollZoom": False}
    code = i18n.current_language()
    if code != i18n.DEFAULT_LANGUAGE:
        config["locale"] = code
        config["locales"] = {
            code: {
                "format": {
                    "months": formats.month_names(),
                    "shortMonths": formats.month_names(abbreviated=True),
                    "days": formats.day_names(),
                    "shortDays": formats.day_names(abbreviated=True),
                    "decimal": formats.decimal_mark(),
                    "thousands": formats.group_separator(),
                },
                "dictionary": {key: str(text) for key, text in PLOTLY_TEXTS.items()},
            }
        }
    return config


def lock_zoom(fig: go.Figure) -> None:
    """Turns off drag and zoom on a 2D figure, so a swipe over it scrolls the page.

    Args:
        fig: The figure to lock, changed in place.
    """
    fig.update_layout(dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)


MAX_WHOLE_TICKS = 5
"""The span of a count axis from which plotly.js steps on whole numbers by itself."""


def count_ticks(highest: int) -> dict[str, Any]:
    """The axis settings that keep the ticks of a count axis on whole numbers.

    A count has no half, but plotly.js can choose a step of 0.2 or 0.5 for an
    axis that spans less than `MAX_WHOLE_TICKS`. A click in the legend hides
    domains, and the axis then fits the bars that stay, so the step must hold
    for every set of domains that the legend can show.

    Args:
        highest: The highest bar of the chart, the stacked total for stacked bars.

    Returns:
        A tick every 1 when `highest` is `MAX_WHOLE_TICKS` or less. Above that,
        the axis must span at least 0 to `MAX_WHOLE_TICKS` after each fit, which
        plotly.js rounds up to a step of 1 or more, so the axis still fits the
        bars that stay but never closer than that. Always `separatethousands`,
        so a count of 1,000 or more takes the group mark of the page on its
        ticks and in the hover values that take the text of the axis (plotly.js
        groups only from 10,000 otherwise).
    """
    settings: dict[str, Any] = {"separatethousands": True}
    if highest <= MAX_WHOLE_TICKS:
        return settings | {"dtick": 1}
    return settings | {"autorangeoptions": {"include": MAX_WHOLE_TICKS}}


def timeline_bins(
    dates: pd.Series, weekly: bool
) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """The first days of the bins of the earliest and the latest date.

    Args:
        dates: The dates of the incidents of a selection.
        weekly: True for weekly bins, False for monthly bins.

    Returns:
        The two bins, or None when `dates` holds no date.
    """
    starts = bin_starts(dates.dropna(), weekly)
    if starts.empty:
        return None
    return starts.min(), starts.max()


WEEK_MS = 7 * 86_400_000

WEEKS_BY_STEP = ((5, WEEK_MS), (10, 2 * WEEK_MS), (14, 3 * WEEK_MS))
"""The most weeks on the date axis for each step: a period of 90 days touches 13 or 14."""

MONTHS_BY_STEP = ((7, "M1"), (14, "M2"))
"""The most months on the date axis for each step: a period of 12 months touches 13."""


def bin_width_ms(weekly: bool) -> int:
    """The width of a timeline bin in milliseconds: a week, or 28 days for a month."""
    return WEEK_MS if weekly else 4 * WEEK_MS


def timeline_axis(
    dates: pd.Series,
    weekly: bool,
    stops: Sequence[pd.Timestamp],
    bins: tuple[pd.Timestamp, pd.Timestamp] | None,
) -> dict[str, Any]:
    """The settings of the date axis of a timeline.

    plotly.js starts the labels of a step in days on a Sunday, and its range can be
    twice as wide as the bars. So the step and the range are set here when the
    axis has few bins: each label is then the first day of a bin, under the
    middle of its bar, and the labels fit a phone.

    Args:
        dates: The dates of the incidents that the chart draws.
        weekly: True for weekly bins, False for monthly bins.
        stops: The dates of the lines that show where a source stops. The range
            holds them too, because only an automatic range grows to hold a line.
        bins: The first and the last bin to show, or None for those of `dates`.

    Returns:
        The settings for `Figure.update_xaxes`. With more bins than the last step
        is for, plotly.js chooses the labels, and also the range (no `range` in
        the result) unless `bins` gives it. The same with no date to draw.
    """
    settings: dict[str, Any] = {"hoverformat": "%-d %b %Y" if weekly else "%b %Y"}
    bars = bins or timeline_bins(dates, weekly)
    if bars is None:
        return settings
    days = [*bars, *stops]
    shown = pd.period_range(min(days), max(days), freq="W" if weekly else "M")
    first, last = shown[0].start_time, shown[-1].start_time
    steps = WEEKS_BY_STEP if weekly else MONTHS_BY_STEP
    step = next((step for most, step in steps if len(shown) <= most), None)
    if step is not None:
        settings |= {
            "tick0": first,
            "dtick": step,
            "tickformat": "%-d %b\n%Y" if weekly else "%b\n%Y",
        }
    elif bins is None:
        return settings
    bin_ms = bin_width_ms(weekly)
    half_bin = pd.Timedelta(milliseconds=bin_ms / 2)
    # The line of the last bin is at its middle, up to 15.5 days after its first day.
    half_gap = pd.Timedelta(milliseconds=(1 - BAR_FILL) * bin_ms / 2)
    end = max([last + half_bin, *(stop + half_gap for stop in stops)])
    return settings | {"range": [first - half_bin, end]}


def timeline_chart(
    in_domain: pd.DataFrame,
    theme: Theme,
    weekly: bool,
    marks: tuple[tuple[str, pd.Timestamp], ...],
    data_date: str = "",
    first_day: str = "",
    bins: tuple[pd.Timestamp, pd.Timestamp] | None = None,
) -> go.Figure:
    """Incidents per week or month of their date, once in each of their domains.

    The bin that holds the date of the data is not over, so its bars are drawn
    lighter, in the colour of their domain, and their hover says so. The same
    holds for the first bin when it starts before the first covered day, because
    it holds only the incidents from that day on.

    Args:
        in_domain: The incidents to draw, once in each of their domains.
        theme: The colours of the page.
        weekly: True for weekly bins, False for monthly bins.
        marks: The short name and the date of each line that shows where a frozen
            source stops. The lines change no bar.
        data_date: The date of the data as `YYYY-MM-DD`: the counts stop there.
            An empty text draws every bar in full.
        first_day: The first day that the selected sources and the period cover,
            as `YYYY-MM-DD`. An empty text marks no first bin.
        bins: The first and the last bin to show, from `timeline_bins`, so
            several timelines share one range. None leaves the range to the
            bars and the lines of this chart.
    """
    colors = theme.colors
    bin_ms = bin_width_ms(weekly)
    counts = timeline_counts(in_domain, weekly)
    fig = px.bar(
        counts,
        x="period",
        y="events",
        color="value",
        category_orders={"value": list(colors)},
        color_discrete_map=colors,
        labels={"period": "", "events": gettext("Incidents"), "value": ""},
    )
    fig.update_traces(
        marker_line_color=theme.surface,
        marker_line_width=1,
        width=BAR_FILL * bin_ms,
        hovertemplate=formats.join("%{x}, %{fullData.name}", "%{y}")
        + "<extra></extra>",
    )
    fig.update_layout(barcornerradius=3)
    fade_bins(
        fig, partial_bin_lines(in_domain["line_date"], weekly, data_date, first_day)
    )
    set_layout(fig, height=384, legend=True)
    fig.update_yaxes(
        **count_ticks(max(counts.groupby("period")["events"].sum(), default=0))
    )
    axis = timeline_axis(
        in_domain["line_date"], weekly, [day for _, day in marks], bins
    )
    fig.update_xaxes(**axis)
    date_range = axis.get("range")
    if marks:
        # The count axis ends below the texts, so they hide no bar and the axis
        # still fits the bars that a click in the legend leaves. Also above 14
        # months, where the date axis has no fixed range.
        fig.update_yaxes(domain=[0, 1 - STOP_LABEL_STEP * len(marks)])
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
        # A fixed range does not grow to hold a text, so the text goes to the wide side.
        leftwards = date_range and day - date_range[0] > date_range[1] - day
        fig.add_annotation(
            x=day,
            y=1 - STOP_LABEL_STEP * place,
            yref="paper",
            text=gettext("%(name)s ends", name=name),
            showarrow=False,
            xanchor="right" if leftwards else "left",
            yanchor="top",
            xshift=-4 if leftwards else 4,
        )
    fig.update_annotations(bgcolor=theme.surface, font_color=theme.ink)
    lock_zoom(fig)
    return fig


def partial_bin_lines(
    line_dates: pd.Series, weekly: bool, data_date: str, first_day: str
) -> dict[pd.Timestamp, list[str]]:
    """The hover lines of the bins that hold only part of their week or month.

    Args:
        line_dates: The dates of the incidents that the chart draws.
        weekly: True for weekly bins, False for monthly bins.
        data_date: The date of the data: its bin is not over.
        first_day: The first covered day: the bin that holds it can be short.

    Returns:
        The lines of each marked bin, by the first day of the bin. A bin can be
        the first and the open bin, and then has both lines.
    """
    lines: dict[pd.Timestamp, list[str]] = {}
    if start := bin_start(data_date, weekly):
        lines[start] = [
            gettext("Counts up to %(date)s; the period is not over.", date=data_date)
        ]
    first_start = bin_start(first_day, weekly)
    if first_start is not None and partial_first_bin_date(
        line_dates, first_day, weekly
    ):
        lines.setdefault(first_start, []).insert(
            0,
            gettext(
                "Counts from %(date)s; the period starts inside this bin.",
                date=first_day,
            ),
        )
    return lines


def fade_bins(fig: go.Figure, lines: dict[pd.Timestamp, list[str]]) -> None:
    """Draw the bars of some bins lighter and add lines to their hover.

    Args:
        fig: A timeline with one bar trace for each domain, changed in place.
        lines: The hover lines of each bin to mark, by the first day of the bin.
            Empty changes nothing.
    """
    if not lines:
        return
    for trace in fig.data:
        found = [lines.get(pd.Timestamp(x), []) for x in trace.x]
        trace.marker.opacity = [OPEN_BIN_OPACITY if line else 1 for line in found]
        trace.customdata = [["".join(f"<br>{text}" for text in line)] for line in found]
        trace.hovertemplate = trace.hovertemplate.replace(
            "<extra>", "%{customdata[0]}<extra>"
        )


def domain_mix_chart(in_domain: pd.DataFrame, theme: Theme) -> go.Figure:
    """Incidents per domain, one bar for each domain that has an incident.

    An incident in two domains counts in both, so the bars can add up to more
    than the number of incidents. The bars are in the order of the legends, in
    the colour of their domain.

    Args:
        in_domain: The incidents to draw, once in each of their domains, from
            `memberships` of `domain_label`.
        theme: The colours of the page.
    """
    counts = domain_counts(in_domain, list(theme.colors))
    labels = list(counts.index)
    values = counts.tolist()
    fig = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker_color=[theme.colors[label] for label in labels],
            text=[formats.number(value) for value in values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate=formats.join("%{y}", "%{x}") + "<extra></extra>",
        )
    )
    fig.update_layout(
        bargap=DOMAIN_BARGAP,
        yaxis={"autorange": "reversed"},
        xaxis={"title": gettext("Incidents"), **count_ticks(max(values, default=0))},
    )
    set_layout(fig, height=70 + 40 * len(labels), right=48)
    lock_zoom(fig)
    return fig


def country_domain_chart(
    by_country_domain: pd.DataFrame, by_country: pd.DataFrame, theme: Theme, top: int
) -> go.Figure:
    """Incidents per country, one stacked bar for each country, in the domain colours.

    An incident that names two countries counts in both bars, and an incident
    in two domains counts in both segments of its bar. Only the `top` countries
    with the most incidents are drawn, the largest first.

    Args:
        by_country_domain: The incidents of each country in each domain, from
            `count_by_country_domain`.
        by_country: The incidents of each country, from `count_by_country`.
        theme: The colours of the page.
        top: The number of countries to draw.

    Raises:
        KeyError: A domain of `by_country_domain` has no colour in the theme.
    """
    missing = sorted(set(by_country_domain["domain"]) - set(theme.colors))
    if missing:
        raise KeyError(f"No colour for the domains {missing}")
    order = country_order(by_country, top)
    fig = go.Figure()
    stacked = pd.Series(0, index=order["code"])
    segments = domain_pivot(by_country_domain, "events", order["code"])
    for domain, color in theme.colors.items():
        if domain not in segments:
            continue
        bars = segments[domain].fillna(0).astype(int)
        if not bars.any():
            continue
        stacked = stacked + bars
        fig.add_bar(
            x=bars.tolist(),
            y=list(order["country"]),
            name=domain,
            orientation="h",
            marker_color=color,
            hovertemplate=formats.join("%{y}, %{fullData.name}", "%{x}")
            + "<extra></extra>",
        )
    fig.update_layout(
        barmode="stack",
        legend_traceorder="normal",
        yaxis={"autorange": "reversed"},
        xaxis={
            "title": gettext("Incidents"),
            **count_ticks(max(stacked, default=0)),
        },
    )
    set_layout(fig, height=85 + 28 * len(order), right=30, legend=True)
    lock_zoom(fig)
    return fig


def coverage_chart(bars: pd.DataFrame) -> go.Figure:
    """One bar per source, from its first to its newest event day, in one colour.

    Sources are not domains, so the bars use the neutral colour and none of the
    domain colours.

    Args:
        bars: `Short name`, `From` and `To` of each source to draw.
    """
    frame = pd.DataFrame(
        {
            "source": bars["Short name"],
            "start": pd.to_datetime(bars["From"]),
            "end": pd.to_datetime(bars["To"]) + pd.Timedelta(days=1),
            "from": [str(day) for day in bars["From"]],
            "to": [str(day) for day in bars["To"]],
        }
    )
    fig = px.timeline(
        frame,
        x_start="start",
        x_end="end",
        y="source",
        custom_data=["from", "to"],
        labels={"source": ""},
    )
    fig.update_traces(
        marker_color=NEUTRAL,
        hovertemplate="%{y}<br>%{customdata[0]} - %{customdata[1]}<extra></extra>",
    )
    fig.update_layout(barcornerradius=3)
    fig.update_yaxes(autorange="reversed")
    set_layout(fig, height=60 + 40 * len(frame))
    lock_zoom(fig)
    return fig


def wrapped(text: str) -> str:
    """Wrap a hover line at `HOVER_WIDTH` characters, with `<br>` between lines.

    A word longer than the width stays whole. The text is escaped for the hover.
    """
    lines = textwrap.wrap(
        text, HOVER_WIDTH, break_long_words=False, break_on_hyphens=False
    )
    return "<br>".join(html.escape(line, quote=False) for line in lines)


def incident_hover(row: pd.Series, domains: Collection[str]) -> str:
    """The hover of a place with one incident: its title, then its fields.

    The domains show only when the incident has several, because the marker of
    such a place has the colour "Several domains".
    """
    fields = [
        (
            str(FIELD_LABELS["date"]),
            date_text(row["date"], row["date_precision"]),
        ),
        (str(FIELD_LABELS["place"]), field_text(row["place"])),
        (str(FIELD_LABELS["category"]), field_text(row["category_label"])),
        (str(FIELD_LABELS["drone_presence"]), field_text(row["drone_presence_label"])),
        (str(FIELD_LABELS["attribution"]), field_text(row["attribution_label"])),
        (str(FIELD_LABELS["attributed_by"]), field_text(row["attributed_by_label"])),
        (str(FIELD_LABELS["actors"]), field_text(row["actor_names"])),
        (
            gettext("Point"),
            field_text(translated(POINT_SOURCES).get(row["geo_precision"])),
        ),
    ]
    if len(domains) > 1:
        fields.insert(3, (str(FIELD_LABELS["domain"]), ", ".join(domains)))
    return "<br>".join(
        [f"<b>{wrapped(row['title'])}</b>"]
        + [wrapped(formats.join(label, value)) for label, value in fields]
    )


def place_hover(place: Place) -> str:
    """The hover of a place: the count, each domain, then the newest incidents."""
    if place.count == 1:
        return incident_hover(place.incidents.iloc[0], list(place.domain_counts))
    lines = [
        f"<b>{gettext('%(count)s incidents here', count=formats.number(place.count))}</b>",
        *(
            wrapped(formats.join(label, formats.number(n)))
            for label, n in place.domain_counts.items()
        ),
        "",
    ]
    points = translated(POINT_SOURCES)
    for _, row in place.incidents.head(HOVER_INCIDENTS).iterrows():
        lines.append(wrapped(row["title"]))
        source = points.get(row["geo_precision"])
        if source:
            lines.append(wrapped(formats.join(gettext("Point"), source)))
    if place.count > HOVER_INCIDENTS:
        lines.append(
            gettext(
                "+%(count)s more", count=formats.number(place.count - HOVER_INCIDENTS)
            )
        )
    return "<br>".join(lines)


POINTS_MAP_HEIGHT = 526
"""The height of the points map under its legend, in pixels."""


def points_map(
    located: pd.DataFrame,
    in_domain: pd.DataFrame,
    theme: Theme,
    style_url: str,
    number_font: str,
    layer: "GnssLayer | None" = None,
) -> go.Figure:
    """One point for each incident, grouped on the map when places are close.

    A place whose incidents are all in one domain has the colour of that domain; a
    place with several domains has the text colour of the theme and the legend entry
    "Several domains". One trace holds the points of each colour. Each incident is
    one point with the hover and the marker size of its place; the browser joins the
    close points of one trace into a disc with their number up to zoom
    `CLUSTER_MAX_ZOOM`, and a group has no hover.

    The figure has the same traces for every filter, each with a `uid` that is the
    same in every language: `Plotly.react` can then change a drawn map in place. It
    fails when a trace goes away, and it pairs traces with no `uid` by position. A
    colour with no incident has one point with no place, and no legend entry. With no
    point at all, plotly.js 4.1 hides the trace, and when its first incidents come it
    draws them without their groups.

    Args:
        located: The incidents with a point.
        in_domain: The domain of each incident.
        theme: The theme of the chart.
        style_url: The URL of the style file of the basemap, from `static_url`.
        number_font: The glyph font of the group numbers, one that the glyph server
            of the style serves.
        layer: The GNSS interference layer of the period, or None for a map with
            no layer. Its cells are in the style, which is then the object of the
            layer and not the URL. Its trace comes first, so the hover of an event
            marker over a cell shows the event.
    """
    several = gettext("Several domains")
    colors = theme.colors | {several: theme.ink}
    codes = [*DOMAIN_LABELS, "several"]
    by_color: dict[str, list[Place]] = {label: [] for label in colors}
    for place in places(located, in_domain, list(theme.colors)):
        label = (
            next(iter(place.domain_counts))
            if len(place.domain_counts) == 1
            else several
        )
        by_color[label].append(place)
    fig = go.Figure()
    style: str | dict[str, Any] = style_url
    if layer is not None:
        larger = gnss_coarse.coarse_rows(layer.rows)
        style = gnss_style.with_cells(
            layer.basemap,
            gnss_style.Cells(larger, layer.larger_url, gnss_coarse.coarse_count()),
            gnss_style.Cells(layer.rows, layer.small_url, len(gnss_coarse.coarse_of())),
            theme.dark,
        )
        fig.add_trace(gnss_hover(layer, larger, theme.dark))
    for code, (label, group) in zip(codes, by_color.items(), strict=True):
        points = [place for place in group for _ in range(place.count)]
        lats: list[float | None] = [place.lat for place in points]
        lons: list[float | None] = [place.lon for place in points]
        hovers = [place_hover(place) for place in group]
        fig.add_trace(
            go.Scattermap(
                uid=f"domain-{code}",
                name=label,
                showlegend=bool(group),
                lat=lats or [None],
                lon=lons or [None],
                mode="markers",
                below="",
                textfont={"family": number_font},
                hovertext=[
                    hover
                    for hover, place in zip(hovers, group, strict=True)
                    for _ in range(place.count)
                ],
                hovertemplate="%{hovertext}<extra></extra>",
                marker={
                    "color": colors[label],
                    "opacity": MARKER_OPACITY,
                    "size": [marker_size(place.count) for place in points],
                },
                cluster={
                    "enabled": True,
                    "maxzoom": CLUSTER_MAX_ZOOM,
                    "color": colors[label],
                    "opacity": (
                        DARK_CLUSTER_OPACITY if theme.dark else LIGHT_CLUSTER_OPACITY
                    ),
                    "size": [
                        marker_size(2) / 2,
                        marker_size(10) / 2,
                        marker_size(100) / 2,
                    ],
                    "step": [10, 100],
                },
            )
        )
    fig.update_layout(
        map={
            "style": style,
            "zoom": 2.7,
            "center": EUROPE_CENTER,
        },
    )
    set_layout(fig, height=POINTS_MAP_HEIGHT, legend=True)
    return fig


@dataclass(frozen=True)
class GnssLayer:
    """The GNSS layer of one period, as the points map draws it."""

    rows: pd.DataFrame
    """The rows of the period: `cell_id`, `low_quality_count`, `total_aircraft_count`
    and `days_with_data`, one row for each cell."""

    small_url: str
    """The URL of the shapes file of the cells, from `static_url`."""

    larger_url: str
    """The URL of the shapes file of the larger cells, from `static_url`."""

    basemap: Mapping[str, Any]
    """The style of the basemap as an object, from `basemap.read_style`."""


def gnss_hover(layer: GnssLayer, larger: pd.DataFrame, dark: bool) -> go.Choroplethmap:
    """The trace that gives the hover of the GNSS layer: the small cells, not visible.

    The style of the map draws the cells (`gnss_style`), because a trace has no zoom
    limit, and a layer of the style has no hover. The hover therefore comes from the
    small cells at every zoom, and gives the larger cell around them too: the share
    matches the colour under the pointer at both sizes. The larger cell has no "Days
    with data", because the days of its small cells do not give its own.

    Args:
        layer: The layer of the period.
        larger: The rows of the larger cells, from `gnss_coarse.coarse_rows`.
        dark: True for the dark theme.
    """
    rows = layer.rows
    around = gnss_coarse.larger_around(rows, larger)
    counts = gnss_coarse.COLUMNS
    return go.Choroplethmap(
        uid="gnss-cells",
        geojson=layer.small_url,
        locations=rows["cell_id"].to_numpy(),
        z=np.zeros(len(rows), dtype="int8"),
        zmin=0,
        zmax=1,
        showscale=False,
        showlegend=False,
        below=gnss_look.look(dark).below,
        marker={"opacity": 0, "line": {"width": 0}},
        text=hover_share(rows),
        hovertext=hover_share(around),
        customdata=np.column_stack(
            [rows[[*counts, "days_with_data"]], around[counts]]
        ).astype("int32"),
        hovertemplate="<br>".join(
            [
                f"<b>{gettext('GNSS cell of about 45 km')}</b>",
                *share_lines(
                    "%{text:.1f}", "%{customdata[0]:,d}", "%{customdata[1]:,d}"
                ),
                gettext("Days with data: %(days)s", days="%{customdata[2]:,d}"),
                f"<b>{gettext('Larger cell around it, about 120 km')}</b>",
                *share_lines(
                    "%{hovertext:.1f}", "%{customdata[3]:,d}", "%{customdata[4]:,d}"
                ),
            ]
        )
        + "<extra></extra>",
    )


def hover_share(rows: pd.DataFrame) -> npt.NDArray[np.float32]:
    """The share of each cell for the hover, as a percentage.

    It is cut down to 0.1, not rounded, so a cell under a bound never shows the
    bound.

    Args:
        rows: The cells, with their two counts.
    """
    low = rows["low_quality_count"].to_numpy(dtype="int64")
    total = rows["total_aircraft_count"].to_numpy(dtype="int64")
    share: npt.NDArray[np.float32] = (low * 1000 // total / 10).astype("float32")
    return share


def share_lines(share: str, low: str, total: str) -> list[str]:
    """The lines of the hover for the share and the two counts of a cell.

    Args:
        share: The variable of the hover template for the share, in percent.
        low: The variable for the aircraft-hours with low navigation quality.
        total: The variable for all the aircraft-hours.
    """
    return [
        gettext(
            "%(share)s of aircraft-hours with low navigation quality",
            share=formats.percent_text(share),
        ),
        gettext("Aircraft-hours with low navigation quality: %(low)s", low=low),
        gettext("Aircraft-hours: %(total)s", total=total),
    ]


def marker_size(count: int) -> int:
    """The diameter of the marker of a place.

    A small dot for one incident, else a disc wide enough for the digits of its
    count. A group disc takes half of it as its radius.
    """
    return SINGLE_MARKER_PX if count == 1 else NUMBER_MARKER_PX + 6 * len(str(count))


def static_url(name: str, base_path: str) -> str:
    """The URL of a file of the static folder, as the browser fetches it.

    Streamlit puts the base path before the static route, and the browser uses
    the URL as the figure gives it, so a URL with no base path fails under one.

    Args:
        name: The name of the file in `src/static/`.
        base_path: The `server.baseUrlPath` option, with or without slashes.
    """
    base = base_path.strip("/")
    return f"/{base}/app/static/{name}" if base else f"/app/static/{name}"


def countries_map_config(base_path: str) -> dict[str, Any]:
    """The Plotly config of the countries map: `chart_config` and the outline URL.

    A trace with a `locationmode` makes plotly.js fetch the outline file of the
    scope of its `geo` subplot, and the default address is a third-party host.
    plotly.js reads the address only from the config, so it is not in the figure.
    The folder name holds a hash of the file, because the static route sets no
    cache header.

    Args:
        base_path: The `server.baseUrlPath` option, with or without slashes.
    """
    config = chart_config()
    config["topojsonURL"] = static_url(read_outline_folder(), base_path) + "/"
    return config


def _project(lon: float, lat: float) -> tuple[float, float]:
    """The point on the conic conformal projection of the `europe` scope.

    The parallels are 0 and 60 degrees and the rotation is 15 degrees east.
    """
    n = math.log(2) / math.log(math.tan(math.radians(60) / 2 + math.pi / 4))
    rho = (1 / n) / math.tan(math.pi / 4 + math.radians(lat) / 2) ** n
    theta = n * math.radians(lon - MAP_ROTATION)
    return rho * math.sin(theta), 1 / n - rho * math.cos(theta)


def _projected_size(box: Box) -> tuple[float, float]:
    """The width and the height of a lon/lat box once projected.

    The edges are sampled, because the parallels and the meridians curve.
    """
    west, south, east, north = box
    steps = range(EDGE_SAMPLES + 1)
    points = [
        _project(west + (east - west) * i / EDGE_SAMPLES, lat)
        for i in steps
        for lat in (south, north)
    ] + [
        _project(lon, south + (north - south) * i / EDGE_SAMPLES)
        for i in steps
        for lon in (west, east)
    ]
    xs, ys = zip(*points, strict=True)
    return max(xs) - min(xs), max(ys) - min(ys)


def countries_box(codes: Collection[str]) -> Box | None:
    """The box that the points map shows for the picked countries.

    The box of a country also holds its part that the countries map does not draw (the
    north of Cyprus, the Canary Islands): some of its incidents are there.

    Args:
        codes: The codes of the countries. One with no box, a country that the countries
            map does not draw, adds nothing.

    Returns:
        The box (west, south, east, north), or None when no country has one.
    """
    boxes = [COUNTRY_BOXES[code] for code in codes if code in COUNTRY_BOXES]
    boxes += [
        box for code, box in PARTS_NOT_ON_THE_COUNTRIES_MAP.items() if code in codes
    ]
    return union(boxes) if boxes else None


def map_view(boxes: dict[str, Box], counted: set[str]) -> dict[str, float]:
    """The centre and the scale of the countries map, fitted to the counted states.

    The box of the counted states with a shape is padded as plotly.js pads a
    fit, and the scale is the largest one at which the padded box fits in the
    frame of the lon/lat ranges.

    Args:
        boxes: The box (west, south, east, north) of each code of the map file.
        counted: The codes that have a count.

    Returns:
        `lon` and `lat` of the centre, and `scale` (1 is the frame of the ranges).
    """
    found = [boxes[code] for code in counted if code in boxes]
    frame_west, frame_south, frame_east, frame_north = MAP_RANGES
    if not found:
        return {
            "lon": (frame_west + frame_east) / 2,
            "lat": (frame_south + frame_north) / 2,
            "scale": 1.0,
        }
    west, south, east, north = union(found)
    pad_lon = (east - west) * MAP_PADDING
    pad_lat = (north - south) * MAP_PADDING
    width, height = _projected_size(
        (west - pad_lon, south - pad_lat, east + pad_lon, north + pad_lat)
    )
    frame_width, frame_height = _projected_size(MAP_RANGES)
    return {
        "lon": (west + east) / 2,
        "lat": (south + north) / 2,
        "scale": min(frame_width / width, frame_height / height),
    }


def countries_map(counts: pd.DataFrame, theme: Theme, url: str) -> go.Figure:
    """The map of the European list that colours each state by its number of events.

    Both traces give the URL of the map file, not the shapes: the browser
    fetches the file once and each trace draws the features of its codes. The
    base trace draws the states of the list with no count, with the border colour
    and no fill.

    Args:
        counts: The incidents of each state, with `code`, `country`, `events` and
            `no_point` (the incidents with no point), from `with_no_point`.
        theme: The theme of the page.
        url: The URL of the map file, from `static_url`.
    """
    shown = counts[counts["code"].isin(COUNTRY_BOXES)]
    border = {"color": theme.border, "width": 0.5}
    clear = "rgba(0,0,0,0)"
    others = sorted(set(COUNTRY_BOXES) - set(shown["code"]))
    fig = go.Figure(
        [
            go.Choropleth(
                geojson=url,
                featureidkey=FEATURE_KEY,
                locations=others,
                z=[0] * len(others),
                colorscale=[[0, clear], [1, clear]],
                showscale=False,
                marker_line=border,
                hoverinfo="skip",
            ),
            go.Choropleth(
                geojson=url,
                featureidkey=FEATURE_KEY,
                locations=shown["code"],
                z=[count_class(count) for count in shown["events"]],
                zmin=-0.5,
                zmax=len(CLASS_LOWER_LIMITS) - 0.5,
                hovertext=[
                    country_hover(str(country), int(events), int(no_point))
                    for country, events, no_point in zip(
                        shown["country"],
                        shown["events"],
                        shown["no_point"],
                        strict=True,
                    )
                ],
                hovertemplate="%{hovertext}<extra></extra>",
                colorscale=class_colorscale(DARK_RAMP if theme.dark else LIGHT_RAMP),
                colorbar={
                    "title": {"text": gettext("Incidents")},
                    "orientation": "h",
                    "x": 0.5,
                    "xanchor": "center",
                    "y": 0,
                    "yanchor": "top",
                    "len": 0.9,
                    "thickness": 14,
                    "tickmode": "array",
                    "tickvals": list(range(len(CLASS_LOWER_LIMITS))),
                    "ticktext": list(CLASS_LABELS),
                },
                marker_line=border,
            ),
        ]
    )
    view = map_view(COUNTRY_BOXES, set(shown["code"]))
    fig.update_geos(
        visible=False,
        bgcolor=clear,
        fitbounds=False,
        scope=SCOPE,
        resolution=RESOLUTION,
        lataxis_range=[MAP_RANGES[1], MAP_RANGES[3]],
        lonaxis_range=[MAP_RANGES[0], MAP_RANGES[2]],
        center={"lon": view["lon"], "lat": view["lat"]},
        projection_scale=view["scale"],
    )
    fig.update_layout(dragmode=False)
    set_layout(fig, height=550)
    return fig


def country_only_chart(counts: pd.DataFrame, theme: Theme, limit: int) -> go.Figure:
    """Horizontal stacked bars by domain, one for each country, with its total at the end.

    The largest total is at the top. Each bar has a fixed height, so the chart
    grows with the number of countries. The total at the end of a bar counts all
    domains and is in no legend group, so it stays when a domain is hidden. It is
    a bar of length zero at the end of each stack, so it follows the end of the
    visible bar and adds nothing to the scale. The hatch key has its own legend, which ignores clicks.

    Args:
        counts: `CountryOnly.counts`, with at least one line.
        theme: The colours of the page.
        limit: The number of countries to draw, the ones with the most incidents.

    Returns:
        The figure.

    Raises:
        KeyError: A domain of `counts` has no colour in the theme.
    """
    colors = theme.colors
    surface = theme.surface
    bars = country_bars(counts, limit)
    rows = bars.drop_duplicates("code")
    names = list(rows["country"])
    present = set(bars["domain"])
    missing = sorted(present - set(colors))
    if missing:
        raise KeyError(f"No colour for the domains {missing}")
    fig = go.Figure()
    for domain in [d for d in colors if d in present]:
        own = bars[bars["domain"] == domain].set_index("country")
        for part, hatched in (("solid", False), ("hatched", True)):
            drawn = own[own[part] > 0]
            texts = [
                domain_hover(domain, str(country), int(row.solid), int(row.hatched))
                for country, row in drawn.iterrows()
            ]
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
                x=drawn[part].astype(int).tolist(),
                y=list(drawn.index),
                orientation="h",
                name=domain,
                legendgroup=domain,
                showlegend=not hatched,
                marker=marker,
                customdata=texts,
                hovertemplate="%{customdata}<extra></extra>",
            )
    fig.add_bar(
        x=[None],
        y=[None],
        orientation="h",
        name=gettext("Hatched: also names other countries"),
        legend="legend2",
        marker={
            "color": NEUTRAL,
            "pattern": {"shape": "/", "bgcolor": NEUTRAL, "fgcolor": surface},
        },
    )
    fig.add_bar(
        x=[0] * len(names),
        y=names,
        orientation="h",
        text=[formats.number(total) for total in rows["total"]],
        textposition="outside",
        cliponaxis=False,
        showlegend=False,
        hoverinfo="skip",
    )
    largest = int(rows["total"].max())
    fig.update_layout(
        barmode="stack",
        barcornerradius=3,
        xaxis={
            "title": gettext("Incidents"),
            "rangemode": "tozero",
            **count_ticks(largest),
        },
        yaxis={
            "categoryorder": "array",
            "categoryarray": names,
            "autorange": "reversed",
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
    )
    set_layout(
        fig,
        height=BAR_ROW_PX * len(names) + BARS_BOTTOM_PX,
        right=BAR_TOTAL_DIGIT_PX * len(formats.number(largest)) + 8,
        legend=True,
    )
    fig.update_layout(margin_b=BARS_BOTTOM_PX)
    lock_zoom(fig)
    return fig


STREAMLIT_LOOK_VERSION = "1.68.0"
"""The Streamlit version whose chart look `streamlit_template` copies.

The copy follows two files of that version: `streamlit_plotly_theme.py`
(`lib/streamlit/elements/lib/`) and `CustomTheme.tsx`
(`frontend/lib/src/components/elements/PlotlyChart/`), with the theme values of
`frontend/lib/src/theme/`. A test fails when the Streamlit pin of `pyproject.toml`
differs, so that the copy is read again at each upgrade.
"""

PX_PER_REM = 16
"""The pixels of one rem, as `convertRemToPx` of Streamlit takes it."""


def faded(colour: str, opacity: float) -> str:
    """The colour of the text with an opacity, as `rgba()`, like `transparentize` of Streamlit.

    Args:
        colour: A `#rrggbb` colour.
        opacity: The share of the colour that stays, 0 to 1.
    """
    return rgba(colour, opacity)


def streamlit_template(
    background: str, text: str, border: str, font: str, heading_font: str
) -> go.layout.Template:
    """The Plotly template that copies the look of `st.plotly_chart` with `theme="streamlit"`.

    It follows Streamlit `STREAMLIT_LOOK_VERSION`. It takes the design values
    as arguments and reads no file. A value that a chart function sets in its own
    layout wins over the template.

    Args:
        background: The page colour, `backgroundColor` of the theme.
        text: The text colour, `textColor` of the theme.
        border: The border colour, `borderColor` of the theme.
        font: The body font, `font` of `[theme]`.
        heading_font: The heading font, `headingFont` of `[theme]`.
    """
    secondary = faded(text, 0.7)
    line = faded(text, 0.1)
    small = 0.75 * PX_PER_REM
    medium = 0.875 * PX_PER_REM
    transparent = "rgba(0, 0, 0, 0)"
    axis_title = {"font": {"color": secondary, "size": medium}}
    tick_font = {"color": secondary, "size": small}
    layout = go.Layout(
        font={"color": secondary, "family": font, "size": small, "weight": 400},
        title={
            "font": {"family": heading_font, "size": PX_PER_REM, "color": text},
            "pad": {"l": 0.25 * PX_PER_REM},
            "xanchor": "left",
            "x": 0,
        },
        legend={
            "title": {"font": {"size": small, "color": secondary}, "side": "top"},
            "valign": "top",
            "bordercolor": transparent,
            "borderwidth": 0,
            "font": {"size": small, "color": text},
        },
        paper_bgcolor=background,
        plot_bgcolor=background,
        yaxis={
            "ticklabelposition": "outside",
            "zerolinecolor": line,
            "title": {**axis_title, "standoff": 1.5 * PX_PER_REM},
            "tickcolor": line,
            "tickfont": tick_font,
            "gridcolor": line,
            "minor": {"gridcolor": line},
            "automargin": True,
        },
        xaxis={
            "zerolinecolor": line,
            "gridcolor": line,
            "showgrid": False,
            "tickfont": tick_font,
            "tickcolor": line,
            "title": {**axis_title, "standoff": 1.25 * PX_PER_REM},
            "minor": {"gridcolor": line},
            "zeroline": False,
            "automargin": True,
            "rangeselector": {
                "bgcolor": background,
                "bordercolor": line,
                "borderwidth": 1,
                "x": 0,
            },
        },
        margin={"pad": 0.5 * PX_PER_REM, "r": 0, "l": 0},
        hoverlabel={
            "bgcolor": background,
            "bordercolor": border,
            "font": {"color": secondary, "family": font, "size": small},
        },
        coloraxis={
            "colorbar": {
                "thickness": 16,
                "xpad": 1.5 * PX_PER_REM,
                "ticklabelposition": "outside",
                "outlinecolor": transparent,
                "outlinewidth": 8,
                "len": 0.75,
                "y": 0.5745,
                "title": axis_title,
                "tickfont": tick_font,
            }
        },
    )
    data = go.layout.template.Data(
        scatter=[
            go.layout.template.data.Scatter(
                marker=go.scatter.Marker(line=go.scatter.marker.Line(width=0))
            )
        ]
    )
    return go.layout.Template(data=data, layout=layout)
