"""Labels, colours, country names, source names and update modes of the dashboard.

This module has no Streamlit code and imports no other module of `tracker.display`
but `formats` and `i18n`, and the registry (`tracker.sources`): the other modules read
the label maps, the country names, the short and shown names of the sources and their
update modes from here. A label is a lazy string, so it follows the language of the
session; `translated` turns a map into texts.
"""

from tracker.display import formats
from tracker.display.i18n import LazyString, gettext, lazy_gettext
from tracker.sources import SOURCES, Source

DOMAIN_LABELS = {
    "air": lazy_gettext("Air"),
    "sabotage": lazy_gettext("Sabotage"),
    "violence": lazy_gettext("Violence"),
    "maritime": lazy_gettext("Maritime"),
    "cyber": lazy_gettext("Cyber"),
    "information": lazy_gettext("Information"),
    "espionage": lazy_gettext("Espionage"),
    "other": lazy_gettext("Other"),
}

CATEGORY_LABELS = {
    "drone_overflight": lazy_gettext("Drone overflight"),
    "airport_disruption": lazy_gettext("Airport disruption"),
    "airspace_incursion": lazy_gettext("Airspace incursion"),
    "airspace_disruption": lazy_gettext("Airspace disruption"),
    "sabotage": lazy_gettext("Sabotage"),
    "arson": lazy_gettext("Arson"),
    "bomb_or_threat": lazy_gettext("Bomb or threat"),
    "assassination": lazy_gettext("Assassination"),
    "cable_or_pipeline_damage": lazy_gettext("Cable or pipeline damage"),
    "vessel_incident": lazy_gettext("Vessel incident"),
    "service_disruption": lazy_gettext("Service disruption"),
    "intrusion": lazy_gettext("Intrusion"),
    "data_theft_or_leak": lazy_gettext("Data theft or leak"),
    "undetermined_cyber_event": lazy_gettext("Cyber event of unknown type"),
    "influence_operation": lazy_gettext("Influence operation"),
    "symbolic_vandalism": lazy_gettext("Symbolic vandalism"),
    "reconnaissance": lazy_gettext("Reconnaissance"),
    "instrumentalised_migration": lazy_gettext("Instrumentalised migration"),
    "unclassified": lazy_gettext("Unclassified"),
}
EVENT_STATUS_LABELS = {
    "confirmed": lazy_gettext("Confirmed"),
    "unconfirmed": lazy_gettext("Reported, not confirmed"),
    "dismissed": lazy_gettext("Dismissed by the source"),
}
DRONE_PRESENCE_LABELS = {
    "confirmed": lazy_gettext("Confirmed"),
    "not_confirmed": lazy_gettext("Not confirmed"),
    "not_substantiated": lazy_gettext("Not substantiated"),
    "ruled_out": lazy_gettext("Ruled out"),
}
ATTRIBUTION_LABELS = {
    "official": lazy_gettext("Attributed by an authority"),
    "assessed": lazy_gettext("Attributed by analysts, media or others"),
    "claimed": lazy_gettext("Claimed by a group"),
    "none": lazy_gettext("No attribution in the source"),
}
ATTRIBUTION_HEADERS = {
    "official": lazy_gettext("Official"),
    "assessed": lazy_gettext("Assessed"),
    "claimed": lazy_gettext("Claimed"),
    "none": lazy_gettext("None"),
}
"""The short name of each attribution, for a column header: `ATTRIBUTION_LABELS` is its help."""

DATE_PRECISION_LABELS = {
    "day": lazy_gettext("Day"),
    "approximate": lazy_gettext("Approximate"),
    "month": lazy_gettext("Month"),
    "year": lazy_gettext("Year"),
}
PLACE_PRECISION_LABELS = {
    "exact": lazy_gettext("Exact"),
    "place": lazy_gettext("Place"),
    "country": lazy_gettext("Country"),
    "sea": lazy_gettext("Sea"),
    "region": lazy_gettext("Region"),
}
"""The header of the column of each value of `geo_precision`: one short word, so that
the six columns of the table show whole on a phone."""

PERIOD_LABELS = {
    "all": lazy_gettext("All time"),
    "12m": lazy_gettext("Last 12 months"),
    "90d": lazy_gettext("Last 90 days"),
    "30d": lazy_gettext("Last 30 days"),
}
"""The label of each period of the period control, by key of `tracker.periods.PERIODS`."""

FIELD_LABELS = {
    "event_id": lazy_gettext("Event id"),
    "source": lazy_gettext("Source"),
    "date": lazy_gettext("Date"),
    "end_date": lazy_gettext("End date"),
    "date_precision": lazy_gettext("Date precision"),
    "countries": lazy_gettext("Country"),
    "place": lazy_gettext("Place"),
    "lat": lazy_gettext("Latitude"),
    "lon": lazy_gettext("Longitude"),
    "geo_precision": lazy_gettext("Place precision"),
    "domain": lazy_gettext("Domain"),
    "category": lazy_gettext("Category"),
    "subcategory": lazy_gettext("Subcategory"),
    "title": lazy_gettext("What"),
    "event_status": lazy_gettext("Status"),
    "drone_presence": lazy_gettext("Drone presence"),
    "actors": lazy_gettext("Actors"),
    "actor_name": lazy_gettext("Threat actor"),
    "attribution": lazy_gettext("Attribution"),
    "attributed_by": lazy_gettext("Attributed by"),
    "url": lazy_gettext("Link"),
    "cluster_id": lazy_gettext("Incident id"),
    "n_sources": lazy_gettext("Sources in this cluster"),
    "is_canonical": lazy_gettext("Main record of the incident"),
}
"""The word for each published column, in the table of an incident, its detail, the
hover of its map place, the filters and the tables of the codes."""
# What each value of the schema lists means, as the data dictionary and decision
# record 0002 give it. A domain has no entry: its meaning is its categories.
EVENT_STATUS_MEANINGS = {
    "confirmed": lazy_gettext("The event itself is established."),
    "unconfirmed": lazy_gettext(
        "The source records the event as reported, not as confirmed."
    ),
    "dismissed": lazy_gettext(
        "The source or an authority denies that the incident happened."
    ),
}
ATTRIBUTION_MEANINGS = {
    "official": lazy_gettext(
        "A government, prosecutor, court or intelligence service named the state."
    ),
    "assessed": lazy_gettext(
        "Analysts, security researchers, the media, the target or a third party "
        "name the state, or the source does not say who does."
    ),
    "claimed": lazy_gettext("A group claimed the act and declares its allegiance."),
    "none": lazy_gettext(
        "No source attributes the event to a state: no state named, or suspicion only."
    ),
}

NEUTRAL = "#898781"
"""The grey of `other`, of the lines that mark a frozen source, of the hatch key and of
the chart buttons."""

# One fixed colour per domain code, checked for colour-blind separation on each theme.
# "Other" stays neutral grey.
LIGHT_PALETTE = {
    "air": "#0C5FB7",
    "sabotage": "#DE7109",
    "violence": "#6E2A1A",
    "maritime": "#0096D7",
    "cyber": "#247046",
    "information": "#D6B355",
    "espionage": "#EC9CB6",
    "other": NEUTRAL,
}
DARK_PALETTE = {
    "air": "#2f7fd0",
    "sabotage": "#e8742a",
    "violence": "#b0558f",
    "maritime": "#8fd0f5",
    "cyber": "#3fc8a0",
    "information": "#f0c040",
    "espionage": "#f098c8",
    "other": NEUTRAL,
}


def translated(labels: dict[str, LazyString]) -> dict[str, str]:
    """The labels as texts, in the language of the current session.

    Use it before a label is a key, a value of a frame or an argument of a
    cached function: a lazy string held there would show the language of a later
    session.
    """
    return {code: str(label) for code, label in labels.items()}


def country_name(code: str) -> str:
    """The name of a country in the language of the current session."""
    return formats.country_name(code)


def country_sort_key(code: str) -> str:
    """Order country codes by their name in the page language, accents ignored."""
    return formats.sort_key(country_name(code))


def shown_name(short_name: str, title: str) -> str:
    """The name of a source in the app: its short name, a dash, then its title.

    When the title starts with the short name followed by a comma or a space, that
    start is not repeated.

    Args:
        short_name: The short name of the source in the registry.
        title: The title of the source in the registry.

    Returns:
        The short name, " — ", then the title or the rest of it.
    """
    if title.startswith(short_name) and title[
        len(short_name) : len(short_name) + 1
    ] in {
        ",",
        " ",
    }:
        title = title[len(short_name) + 1 :].lstrip()
    return f"{short_name} — {title}"


def update_mode(source: Source) -> str:
    """How often the data of a source changes, in the language of the session.

    Args:
        source: The registry entry.

    Returns:
        The `refresh` text of the entry when it has one, else the default of its
        kind.
    """
    if source.refresh:
        return gettext(source.refresh)
    if source.kind == "live":
        return gettext("Daily refresh")
    return gettext("Frozen snapshot")


SOURCE_NAMES = {name: source.short_name for name, source in SOURCES.items()}
SHOWN_NAMES = {
    name: shown_name(source.short_name, source.title)
    for name, source in SOURCES.items()
}
