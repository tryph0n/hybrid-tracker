"""Labels, colours and country names of the dashboard.

This module has no Streamlit code and imports no other module of `tracker.display`
but `i18n`: the other modules read the label maps and the country names from here.
A label is a lazy string, so it follows the language of the session; `translated`
turns a map into texts.
"""

import pycountry

from tracker.display.i18n import LazyString, lazy_gettext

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
    "assessed": lazy_gettext("Assessed by the source's analysts"),
    "claimed": lazy_gettext("Claimed by a group"),
    "none": lazy_gettext("No attribution in the source"),
}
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
        "The source's analysts or a security vendor judge the state responsible."
    ),
    "claimed": lazy_gettext("A group claimed the act and declares its allegiance."),
    "none": lazy_gettext(
        "No source attributes the event to a state: no state named, or suspicion only."
    ),
}

NEUTRAL = "#898781"
"""The grey of `other`, of the lines that mark a frozen source and of the hatch key."""

# One fixed colour per domain code, checked for colour-blind separation on each theme.
# "Other" stays neutral grey.
LIGHT_PALETTE = {
    "air": "#0072b2",
    "sabotage": "#d55e00",
    "violence": "#7a1f5c",
    "maritime": "#56b4e9",
    "cyber": "#00634a",
    "information": "#c99700",
    "espionage": "#e58fc0",
    "other": NEUTRAL,
}
DARK_PALETTE = {
    "air": "#2f7fd0",
    "sabotage": "#e8742a",
    "violence": "#b0558f",
    "maritime": "#8fd0f5",
    "cyber": "#3fd0a0",
    "information": "#f0c040",
    "espionage": "#f0a0c8",
    "other": NEUTRAL,
}


def translated(labels: dict[str, LazyString]) -> dict[str, str]:
    """The labels as texts, in the language of the current session.

    Use it before a label is a key, a value of a frame or an argument of a
    cached function: a lazy string held there would show the language of a later
    session.
    """
    return {code: str(label) for code, label in labels.items()}


UNREGISTERED_COUNTRIES = {"XK": "Kosovo"}


def country_name(code: str) -> str:
    """The common name of a country from its ISO 3166-1 alpha-2 code.

    A code of the European list that pycountry does not know (`XK`, Kosovo)
    gets its fixed name. Any other unknown code gives the code.
    """
    if code in UNREGISTERED_COUNTRIES:
        return UNREGISTERED_COUNTRIES[code]
    country = pycountry.countries.get(alpha_2=code)
    if country is None:
        return code
    return getattr(country, "common_name", country.name)
