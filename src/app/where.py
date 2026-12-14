"""The Where section and the countries section of the page."""

import pandas as pd
import streamlit as st

from app import cache
from app.blocks import CHART_CONFIG, chart_blocks, chart_note, map_credit
from app.language import session_language
from tracker.display import charts
from tracker.display.charts import Theme
from tracker.display.i18n import gettext
from tracker.display.texts import (
    count_title,
    country_only_caption,
    map_notes,
    no_country_line,
    no_country_title,
    split_line,
)
from tracker.display.views import (
    Shown,
    bars_min_width,
    coordinate_coverage,
    has_point,
    no_country_places,
    stacked_incidents,
    where_split,
    without_place,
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


def render_where(
    shown: Shown,
    theme: Theme,
    countries: list[str],
    events_page: st.Page,
    events_params: dict[str, list[str]],
) -> None:
    """Draw the Where section: the map, the country bars and the places-less list.

    Args:
        shown: The tables of the filter state.
        theme: The theme of the charts.
        countries: The countries chosen in the sidebar.
        events_page: The Events page, which the link under the split line opens.
        events_params: The query parameters of that link.
    """
    lines = shown.lines
    bars = shown.bars
    st.divider()
    st.subheader(gettext("Where"))
    located = lines[has_point(lines)]
    coverage = coordinate_coverage(shown.listed)
    split = where_split(lines)
    without_names = ", ".join(
        cache.SHOWN_NAMES[name] for name in coverage.sources_without
    )
    st.markdown(split_line(split, with_bars=not bars.counts.empty))
    st.page_link(
        events_page,
        label=gettext("List the incidents on the Events page"),
        query_params=events_params,
    )

    st.markdown(f"#### {count_title(split.located, 'located')}")
    if located.empty:
        st.info(
            gettext(
                "None of the selected events has coordinates. Sources with no "
                "coordinates: %(names)s.",
                names=without_names,
            )
        )
    else:
        st.plotly_chart(
            cache.points_map(located, shown.in_domain, theme, session_language()),
            config=CHART_CONFIG,
        )
        map_credit(theme.dark)
        chart_blocks(
            map_notes(
                stacked_incidents(located),
                [cache.SHOWN_NAMES[name] for name in coverage.sources_with],
                [cache.SHOWN_NAMES[name] for name in coverage.sources_without],
            )
        )
    if split.countries_only:
        st.markdown(f"#### {count_title(split.countries_only, 'country_only')}")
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
                    cache.country_only_chart(bars.counts, theme, session_language()),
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
                "date": st.column_config.DateColumn(
                    gettext("Date"), format="YYYY-MM-DD"
                ),
                "date_precision": gettext("Date precision"),
                "place": gettext("Place"),
                "domain_label": gettext("Domain"),
                "category_label": gettext("Category"),
                "title": st.column_config.TextColumn(gettext("What"), width="large"),
            },
        )


def render_countries(by_country: pd.DataFrame, theme: Theme) -> None:
    """Draw the countries section: the map and the bars of the incidents.

    Args:
        by_country: The incidents of each country.
        theme: The theme of the charts.
    """
    st.divider()
    st.subheader(gettext("Incidents per country"))
    st.markdown(f"#### {gettext('Incidents per country, states of the European list')}")
    url = charts.static_url(
        charts.COUNTRY_MAP["file"], str(st.get_option("server.baseUrlPath") or "")
    )
    st.plotly_chart(
        cache.countries_map(by_country, theme, url, session_language()),
        config=CHART_CONFIG,
    )
    chart_note(
        gettext(
            "Incidents per country, states of the European list only. An incident "
            "counts once in each country that one of its sources gives it."
        )
    )
    most_affected = gettext(
        "Most affected countries (top %(top)d, ties kept)", top=charts.TOP_COUNTRIES
    )
    st.markdown(f"#### {most_affected}")
    st.plotly_chart(
        cache.countries_bar(by_country, session_language()), config=CHART_CONFIG
    )
    chart_note(
        gettext(
            "Counts every selected incident that names the country, with or "
            "without a point on the map."
        )
    )
