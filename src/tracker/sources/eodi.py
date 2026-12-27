"""European Observatory of Drone Incidents (EODI) - live source.

The observatory republishes its full register every hour, so each download
replaces our copy entirely. Licence: CC BY 4.0.
https://droneobservatory.eu
"""

import io
import json
from collections.abc import Mapping
from typing import override

import pandas as pd

from tracker.clock import utc_text
from tracker.errors import UserError
from tracker.schema import COLUMNS, make_event_id, read_csv
from tracker.sources.base import EventSource
from tracker.store import Payload

LOCATED_URL = "https://droneobservatory.eu/datos/incidentes.csv"
UNLOCATED_URL = "https://droneobservatory.eu/datos/incidentes_sin_ubicacion.json"
LOCATED_NAME = "incidentes.csv"
UNLOCATED_NAME = "incidentes_sin_ubicacion.json"
INCIDENT_PAGE = "https://droneobservatory.eu/{id}"

CATEGORY = {
    "sobrevuelo": "drone_overflight",
    "interrupcion_aeroportuaria": "airport_disruption",
    "incursion": "airspace_incursion",
}

# EODI "estado": does an authority say that the incident happened? Four codes
# are known. "desmentido" is EODI's "Denied": "Una autoridad niega el
# incidente." An unknown code is not guessed: it gives an empty event_status,
# which `validate` rejects.
EVENT_STATUS = {
    "confirmado": "confirmed",
    "atribuido": "confirmed",
    "notificado": "unconfirmed",
    "desmentido": "dismissed",
}

# EODI "presencia_dron": does an authority attribute the incident to a drone?
DRONE_PRESENCE = {
    "confirmada": "confirmed",
    "no_confirmada": "not_confirmed",
    "no_acreditada": "not_substantiated",
    "descartada": "ruled_out",
}

# EODI "inicio_precision", as its incident pages label it: "dia" day only,
# "hora" approximate time, "minuto" exact time, "aproximada" approximate date.
DATE_PRECISION = {
    "dia": "day",
    "hora": "day",
    "minuto": "day",
    "aproximada": "approximate",
}

# EODI gives the attributed actor in the language of the attributing authority.
# Each name maps to an ISO 3166-1 alpha-2 code. Listed explicitly because
# guessing from the spelling is unsafe ("Belarus" contains "rus"). An unknown
# name stops the ingestion. Ukraine is outside the five tracked states: the row
# keeps its code, as record 0002 fixes.
ACTOR_CODES = {
    "Rosja": "RU",
    "Federacja Rosyjska": "RU",
    "Federația Rusă": "RU",
    "Russland": "RU",
    "Ryssland": "RU",
    "Russia": "RU",
    "Rusia": "RU",
    "Rusija": "RU",
    "Russie": "RU",
    "Rusland": "RU",
    "Krievija": "RU",
    "Venemaa": "RU",
    "Venäjä": "RU",
    "Rusko": "RU",
    "Oroszország": "RU",
    "Русия": "RU",
    "Ρωσία": "RU",
    "Belarus": "BY",
    "Białoruś": "BY",
    "Weißrussland": "BY",
    "Vitryssland": "BY",
    "Baltkrievija": "BY",
    "Valgevene": "BY",
    "Bělorusko": "BY",
    "Belarusz": "BY",
    "Беларус": "BY",
    "Λευκορωσία": "BY",
    "Ukraina": "UA",
    "Ucraina": "UA",
}

# EODI "lugar.nivel" of an unlocated incident: how precisely the place is known.
# "region" is a county, a coast or a sea of the country, for example "Tulcea,
# Romania". It can have the name of a town, and EODI does not say where in the
# region the incident took place, so it is not a "place": the build gives a
# "place" the coordinates of the town of its name.
GEO_PRECISION = {
    "localidad": "place",
    "region": "region",
    "pais": "country",
}


def reshape_unlocated(payload: bytes) -> pd.DataFrame:
    """Incidents without exact coordinates, reshaped like the CSV rows.

    The frame has no `latitud` or `longitud` column: after the concat in
    `normalize` those cells are empty. `fin` and `nivel` come from
    `tiempo.fin.valor` and `lugar.nivel`; an absent `fin` stays empty. The
    columns `atribucion_actor` and `atribucion_autoridad` come from the object
    `atribucion` (`actor`, `autoridad`), empty when it is null, so `map_frame`
    treats the two files in one way.

    Args:
        payload: The bytes of the JSON file.

    Returns:
        One row per incident, with the CSV column names the other rows use.

    Raises:
        KeyError: A JSON field other than `tiempo.fin` is missing, including
            `tipo`, `actor` and `autoridad` of an `atribucion`.
        UserError: An `atribucion` has a `tipo` other than "estado".
    """
    incidents = json.loads(payload)["incidentes"]

    rows = []
    for incident in incidents:
        attribution = incident.get("atribucion")
        if attribution is not None and attribution["tipo"] != "estado":
            raise UserError(
                f"The actor of {incident['id']} is not a state: {attribution['tipo']!r}"
            )
        rows.append(
            {
                "id": incident["id"],
                "tipo": incident["tipo"],
                "estado": incident["estado"]["actual"],
                "presencia_dron": incident["presencia_dron"],
                "titulo_en": incident["titulo"]["en"],
                "inicio": incident["tiempo"]["inicio"]["valor"],
                "inicio_precision": incident["tiempo"]["inicio"]["precision"],
                "fin": incident["tiempo"].get("fin", {}).get("valor"),
                "nivel": incident["lugar"]["nivel"],
                "pais": incident["lugar"]["pais"],
                "lugar_en": incident["nombres"]["lugar"]["en"],
                "atribucion_actor": attribution and attribution["actor"],
                "atribucion_autoridad": attribution and attribution["autoridad"],
                "enlace": INCIDENT_PAGE.format(id=incident["id"]),
            }
        )
    return pd.DataFrame(rows)


def map_frame(raw: pd.DataFrame) -> pd.DataFrame:
    """Map EODI columns to the unified schema.

    Args:
        raw: EODI rows with the columns `id`, `inicio`, `inicio_precision`,
            `fin`, `pais`, `lugar_en`, `latitud`, `longitud`, `tipo`,
            `titulo_en`, `estado`, `presencia_dron`, `atribucion_actor`,
            `atribucion_autoridad` and `enlace`. The column `nivel` is needed
            only for a row without coordinates.

    Returns:
        The rows with exactly the columns of `tracker.schema.COLUMNS`. An
        unknown `tipo` or `estado` leaves `category` or `event_status` empty,
        which `validate` rejects. An unknown `presencia_dron` keeps its raw
        value, which `validate` rejects too; an empty one stays empty.

    Raises:
        KeyError: A column of `raw` is missing.
        UserError: An unknown date precision, actor or `nivel`, or a row whose
            `estado` is "atribuido" or that has an `atribucion_autoridad`, but
            has no `atribucion_actor`. The message names the ids.
    """
    nivel = raw["nivel"] if "nivel" in raw else pd.Series(pd.NA, index=raw.index)
    actors = raw["atribucion_actor"].map(actor_code, na_action=None)
    attributed = actors.notna()
    lost = (raw["estado"].eq("atribuido") | raw["atribucion_autoridad"].notna()) & ~(
        attributed
    )
    if lost.any():
        ids = ", ".join(raw.loc[lost, "id"])
        raise UserError(f"Attribution without an actor: {ids}")
    events = pd.DataFrame(
        {
            "event_id": raw["id"].map(lambda i: make_event_id(EodiSource.key, i)),
            "source": EodiSource.key,
            "date": raw["inicio"].str[:10],
            "end_date": raw["fin"].str[:10],
            "date_precision": raw["inicio_precision"].map(date_precision),
            "countries": raw["pais"],
            "place": raw["lugar_en"],
            "lat": raw["latitud"],
            "lon": raw["longitud"],
            "geo_precision": [
                geo_precision(located, level)
                for located, level in zip(raw["latitud"].notna(), nivel)
            ],
            "domain": "air",
            "category": raw["tipo"].map(CATEGORY),
            "subcategory": raw["tipo"],
            "title": raw["titulo_en"],
            "event_status": raw["estado"].map(EVENT_STATUS),
            "drone_presence": raw["presencia_dron"]
            .map(DRONE_PRESENCE)
            .fillna(raw["presencia_dron"]),
            "actors": actors,
            "actor_name": pd.NA,
            "attribution": attributed.map({True: "official", False: "none"}),
            "attributed_by": raw["atribucion_autoridad"].where(attributed),
            "url": raw["enlace"],
        }
    )
    return events[COLUMNS]


def date_precision(value: str) -> str:
    """Translate EODI's date precision into a DATE_PRECISIONS value.

    Args:
        value: The `inicio_precision` text, a key of `DATE_PRECISION`.

    Raises:
        ValueError: `value` is not a key of `DATE_PRECISION`.
    """
    if value not in DATE_PRECISION:
        raise UserError(f"Unknown date precision {value!r}: add it to DATE_PRECISION")
    return DATE_PRECISION[value]


def geo_precision(located: bool, level: str | float) -> str:
    """Translate the position of a row into a GEO_PRECISIONS value.

    Args:
        located: True when the row has coordinates.
        level: The `nivel` text of an unlocated row, a key of `GEO_PRECISION`.

    Returns:
        "exact" for a located row, otherwise the value of `GEO_PRECISION`.

    Raises:
        ValueError: The row has no coordinates and `level` is not a key of
            `GEO_PRECISION`.
    """
    if located:
        return "exact"
    if level not in GEO_PRECISION:
        raise UserError(f"Unknown nivel {level!r}: add it to GEO_PRECISION")
    return GEO_PRECISION[level]


def actor_code(actor: str | float) -> str | float:
    """Translate EODI's attributed actor into an ISO 3166-1 alpha-2 code.

    Args:
        actor: The `atribucion_actor` name, or NaN when nobody is attributed.

    Returns:
        The code of the state, or NaN when nobody is attributed.

    Raises:
        ValueError: `actor` is not a key of `ACTOR_CODES`.
    """
    if pd.isna(actor):
        return pd.NA
    if actor not in ACTOR_CODES:
        raise UserError(f"Unknown actor {actor!r}: add it to ACTOR_CODES")
    return ACTOR_CODES[actor]


class EodiSource(EventSource):
    """The register of the observatory: a CSV file and a JSON file."""

    key = "eodi"

    @override
    def extract(self) -> list[Payload]:
        """Download the two files of the register.

        Returns:
            One payload for the located incidents (CSV) and one for the
            unlocated ones (JSON), named `LOCATED_NAME` and `UNLOCATED_NAME`.
        """
        return [
            self.download(LOCATED_NAME, LOCATED_URL),
            self.download(UNLOCATED_NAME, UNLOCATED_URL),
        ]

    @override
    def normalize(self, files: Mapping[str, bytes]) -> pd.DataFrame:
        """Map the stored payloads of the register to the unified schema.

        Args:
            files: The bytes of the payloads, by name: `LOCATED_NAME` and
                `UNLOCATED_NAME`.

        Returns:
            Located incidents (CSV) and unlocated ones (JSON), mapped by
            `map_frame`.

        Raises:
            KeyError: A payload is missing, a column is missing (see
                `map_frame`) or a JSON field is missing (see
                `reshape_unlocated`).
            UserError: An unknown date precision, actor or `nivel`, or an
                attribution that the adapter does not know (see `map_frame`
                and `reshape_unlocated`).
        """
        located = read_csv(io.BytesIO(files[LOCATED_NAME]))
        unlocated = reshape_unlocated(files[UNLOCATED_NAME])
        return map_frame(pd.concat([located, unlocated], ignore_index=True))

    @override
    def updated_by_source(self, files: Mapping[str, bytes]) -> str | None:
        """The newest `ultima_actualizacion` of the rows of the two files.

        The CSV file has it as a column, the JSON file in
        `incidentes[].control.ultima_actualizacion.valor`. The values have the
        minute and a `Z`, with no seconds. The HTTP `Last-Modified` header is
        not read: it is the time when the server cache took the file, not a
        change of the data. A change that only removes rows moves no date.

        Args:
            files: The bytes of the payloads, by name: `LOCATED_NAME` and
                `UNLOCATED_NAME`.

        Returns:
            The newest date in UTC, with seconds, or None when no row has one.

        Raises:
            KeyError: A payload is missing.
        """
        located = read_csv(io.BytesIO(files[LOCATED_NAME]))
        dates = list(located.get("ultima_actualizacion", []))
        for incident in json.loads(files[UNLOCATED_NAME])["incidentes"]:
            dates.append(
                incident.get("control", {}).get("ultima_actualizacion", {}).get("valor")
            )
        newest = pd.to_datetime(pd.Series(dates, dtype="object"), utc=True).max()
        if pd.isna(newest):
            return None
        return utc_text(newest)


ADAPTER = EodiSource()
