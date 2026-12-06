"""Tramo terrestre en bus: envuelve `alsa bus` (alsa-cli) y parsea su JSON."""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
from datetime import datetime
from functools import cache
from importlib import resources

from tripes.models import GroundLeg
from tripes.renfe import GroundError

SEARCH_TIMEOUT_SECONDS = 120


def ensure_alsa_cli() -> None:
    if shutil.which("alsa") is None:
        raise GroundError("alsa-cli no está instalado: sin buses en esta búsqueda")


@cache
def station_ids() -> dict[str, str]:
    """Ciudad → ID de estación de Alsa. Por ID, alsa-cli no descarga la lista entera."""
    path = resources.files("tripes").joinpath("data", "alsa_stations.csv")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise GroundError(f"no se pudo leer alsa_stations.csv: {e}") from e
    rows = csv.DictReader(text.splitlines())
    return {row["city"].strip(): row["alsa_station_id"].strip() for row in rows}


def search_bus(from_city: str, to_city: str, travel_date: str) -> list[GroundLeg]:
    """Buses Alsa entre dos ciudades en una fecha (YYYY-MM-DD); tarifa más barata por bus.

    Una ciudad sin estación de Alsa en el CSV no tiene buses: no se pregunta.
    """
    origin_id = station_ids().get(from_city)
    dest_id = station_ids().get(to_city)
    if origin_id is None or dest_id is None or origin_id == dest_id:
        return []
    ensure_alsa_cli()
    alsa_date = datetime.strptime(travel_date, "%Y-%m-%d").strftime("%d/%m/%Y")
    cmd = ["alsa", "bus", origin_id, dest_id, "-d", alsa_date, "--format", "json"]
    try:
        proc = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=SEARCH_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired as e:
        raise GroundError(
            f"alsa bus {from_city}→{to_city} no respondió en {SEARCH_TIMEOUT_SECONDS}s"
        ) from e
    except OSError as e:
        raise GroundError(f"no se pudo ejecutar alsa: {e}") from e

    if proc.returncode != 0:
        hint = _stderr_error(proc.stderr) or "fallo desconocido"
        raise GroundError(f"alsa bus {from_city}→{to_city} falló (exit {proc.returncode}): {hint}")
    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise GroundError(
            f"salida no-JSON de alsa bus {from_city}→{to_city}: {proc.stdout[:200]!r}"
        ) from e
    return legs_from_payload(doc, from_city, to_city)


def legs_from_payload(doc: dict, from_city: str, to_city: str) -> list[GroundLeg]:
    buses = doc.get("buses") or []
    shop_url = (doc.get("shop") or {}).get("url", "")
    legs: list[GroundLeg] = []
    malformed = 0
    for bus in buses:
        if not bus.get("available", False) or bus.get("cheapest_price_eur") is None:
            continue
        try:
            legs.append(
                GroundLeg(
                    from_city=from_city,
                    to_city=to_city,
                    service=f"Alsa {bus.get('service_type') or ''}".strip(),
                    departure=datetime.fromisoformat(bus["departure"]),
                    arrival=datetime.fromisoformat(bus["arrival"]),
                    duration_minutes=bus["duration_minutes"],
                    changes=bus["transfers"],
                    price_eur=float(bus["cheapest_price_eur"]),
                    shop_url=shop_url,
                    mode="bus",
                )
            )
        except (KeyError, ValueError, TypeError):
            malformed += 1
    if buses and malformed == len(buses):
        raise GroundError(
            f"ningún bus de {from_city}→{to_city} se pudo interpretar ({malformed} malformados)"
        )
    return legs


def _stderr_error(stderr: str) -> str:
    """Extrae el mensaje del JSON de error que alsa-cli escribe en stderr."""
    try:
        return (json.loads(stderr) or {}).get("error", {}).get("message", "")
    except json.JSONDecodeError:
        return ""
