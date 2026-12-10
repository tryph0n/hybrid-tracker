"""Labels, colours and country names of the dashboard.

This module has no Streamlit code and imports no other module of `tracker.display`:
the other modules read the label maps and the country names from here.
"""

import pycountry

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


def country_iso3(code: str) -> str | None:
    """The ISO 3166-1 alpha-3 code of a country from its alpha-2 code, or None if unknown."""
    country = pycountry.countries.get(alpha_2=code)
    return country.alpha_3 if country else None
