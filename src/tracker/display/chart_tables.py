"""The counts behind the charts and the tables that give the same counts as text.

Plain functions on frames, with no Streamlit code, so the app and the static
front page use them alike. The charts (`tracker.display.charts`) take their bars
from the count functions here, so a table and its chart come from one count and
cannot differ. A table writes each domain in text, with the label of the page
language that the frames hold, and leaves a cell with no incident empty.
"""

from collections.abc import Sequence

import pandas as pd

from tracker.display.i18n import gettext
from tracker.display.labels import country_name
from tracker.display.views import bin_starts, sort_by_name


def timeline_counts(in_domain: pd.DataFrame, weekly: bool) -> pd.DataFrame:
    """Count the incidents of each bin and domain, as the bars of the timeline do.

    Args:
        in_domain: The incidents to count, once in each of their domains, with
            `line_date` and `value`.
        weekly: True for weekly bins, False for monthly bins.

    Returns:
        One line for each bin and domain with an incident, with `period` (the
        first day of the bin), `value` (the domain) and `events`.
    """
    period = bin_starts(in_domain["line_date"], weekly)
    return (
        in_domain.groupby([period.rename("period"), "value"])
        .size()
        .reset_index(name="events")
    )


def domain_counts(in_domain: pd.DataFrame, domains: Sequence[str]) -> pd.Series:
    """Count the incidents of each domain, as the bars of the domains do.

    Args:
        in_domain: The incidents to count, once in each of their domains, with
            `cluster_id` and `value`.
        domains: The domains in the order of the legends.

    Returns:
        The incidents of each domain that has one, by domain, in the order of
        `domains`.
    """
    counts = in_domain.groupby("value")["cluster_id"].nunique()
    return counts[[domain for domain in domains if domain in counts.index]].astype(int)


def country_order(by_country: pd.DataFrame, top: int) -> pd.DataFrame:
    """List the `top` countries with the most incidents, as the bars of the countries do.

    Args:
        by_country: The incidents of each country, from `count_by_country`.
        top: The number of countries to keep.

    Returns:
        The countries with `code`, `total` (their incidents) and `country`,
        the most incidents first, then by name.
    """
    return (
        by_country.rename(columns={"events": "total"})
        .assign(country=lambda t: t["code"].map(country_name))
        .pipe(sort_by_name, ["total", "country"], ascending=[False, True])
        .head(top)
    )


def timeline_table(
    in_domain: pd.DataFrame, weekly: bool, domains: Sequence[str]
) -> pd.DataFrame:
    """The table of the timeline: one row for each bin with an incident, oldest first.

    A bin is written as the first day of the week (`2026-12-21`) or as the month
    (`2026-12`), a form that sorts in time as text.

    Args:
        in_domain: The incidents of the chart, as for `timeline_counts`.
        weekly: True for weekly bins, False for monthly bins.
        domains: The domains in the order of the legends. A domain with no
            incident has no column.

    Returns:
        The first column names the bin, then one column for each domain with
        its incidents in the bin. A cell with no incident is empty. The frame
        has no row when no incident is drawn.
    """
    counts = timeline_counts(in_domain, weekly)
    first = gettext("Week starting") if weekly else gettext("Month")
    if counts.empty:
        return pd.DataFrame({first: pd.Series(dtype=str)})
    by_period = counts.pivot(index="period", columns="value", values="events")
    named = [domain for domain in domains if domain in by_period.columns]
    table = by_period[named].astype("Int64").sort_index()
    form = "%Y-%m-%d" if weekly else "%Y-%m"
    table.insert(0, first, pd.DatetimeIndex(table.index).strftime(form))
    return table.reset_index(drop=True)


def domain_table(in_domain: pd.DataFrame, domains: Sequence[str]) -> pd.DataFrame:
    """The table of the domain bars: one row for each domain with an incident.

    Args:
        in_domain: The incidents of the chart, as for `domain_counts`.
        domains: The domains in the order of the legends.

    Returns:
        The columns Domain and Incidents. The frame has no row when no incident
        is drawn.
    """
    counts = domain_counts(in_domain, domains)
    return pd.DataFrame(
        {
            gettext("Domain"): counts.index.to_numpy(dtype=str),
            gettext("Incidents"): counts.to_numpy(),
        }
    )


def country_table(
    by_country_domain: pd.DataFrame,
    by_country: pd.DataFrame,
    domains: Sequence[str],
    top: int,
) -> pd.DataFrame:
    """The table of the country bars: one row for each bar, in the same order.

    Args:
        by_country_domain: The incidents of each country in each domain, from
            `count_by_country_domain`.
        by_country: The incidents of each country, from `count_by_country`.
        domains: The domains in the order of the legends. A domain with no
            incident in the countries drawn has no column.
        top: The number of countries drawn.

    Returns:
        The columns Country, Incidents (the incidents of the country, each
        counted once), then one column for each domain. An incident in two
        domains counts in both columns, so the columns can add up to more than
        Incidents. A cell with no incident is empty. The frame has no row when
        no country is named.
    """
    order = country_order(by_country, top)
    by_domain = by_country_domain.pivot(
        index="code", columns="domain", values="events"
    ).reindex(order["code"])
    table = pd.DataFrame(
        {
            gettext("Country"): order["country"].to_numpy(),
            gettext("Incidents"): order["total"].to_numpy(),
        }
    )
    for domain in domains:
        if domain in by_domain and by_domain[domain].notna().any():
            table[domain] = by_domain[domain].astype("Int64").to_numpy()
    return table
