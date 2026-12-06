"""Vuelos Vueling: envuelve `vueling search` (vueling-cli) y parsea su JSON."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

from tripes.models import AirLeg

SEARCH_TIMEOUT_SECONDS = 120
MADRID_TZ = ZoneInfo("Europe/Madrid")
CANARY_TZ = ZoneInfo("Atlantic/Canary")
CANARY_IATAS = {"LPA", "TFS", "TFN", "ACE", "FUE", "SPC", "VDE", "GMZ"}


class VuelingError(RuntimeError):
    """Vueling no respondió; la búsqueda sigue solo con Ryanair."""


def ensure_vueling_cli() -> None:
    if shutil.which("vueling") is None:
        raise VuelingError("vueling-cli no está instalado: sin vuelos Vueling en esta búsqueda")


def search_flights(origin: str, dest: str, travel_date: str) -> list[AirLeg]:
    """Vuelos directos de Vueling en una fecha (YYYY-MM-DD); tarifa más barata por vuelo."""
    cmd = ["vueling", "search", origin, dest, "-d", travel_date, "--format", "json"]
    try:
        proc = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=SEARCH_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired as e:
        raise VuelingError(
            f"vueling search {origin}→{dest} no respondió en {SEARCH_TIMEOUT_SECONDS}s"
        ) from e
    except OSError as e:
        raise VuelingError(f"no se pudo ejecutar vueling: {e}") from e

    if proc.returncode != 0:
        hint = _stderr_error(proc.stderr) or "fallo desconocido"
        raise VuelingError(
            f"vueling search {origin}→{dest} falló (exit {proc.returncode}): {hint}"
        )
    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise VuelingError(
            f"salida no-JSON de vueling search {origin}→{dest}: {proc.stdout[:200]!r}"
        ) from e
    return legs_from_payload(doc)


def legs_from_payload(doc: dict) -> list[AirLeg]:
    flights = doc.get("flights") or []
    shop_url = (doc.get("shop") or {}).get("url", "")
    legs: list[AirLeg] = []
    malformed = 0
    for flight in flights:
        try:
            origin = flight["origin"]
            dest = flight["destination"]
            legs.append(
                AirLeg(
                    origin_iata=origin,
                    dest_iata=dest,
                    airline="Vueling",
                    departure=_local(flight["departure_utc"], origin),
                    arrival=_local(flight["arrival_utc"], dest),
                    duration_minutes=flight["duration_minutes"],
                    stops=0,
                    price_eur=float(flight["price_eur"]),
                    currency=flight.get("currency") or "EUR",
                    booking_url=shop_url,
                    self_transfer=False,
                )
            )
        except (KeyError, ValueError, TypeError):
            malformed += 1
    if flights and malformed == len(flights):
        raise VuelingError(
            f"ningún vuelo de Vueling se pudo interpretar ({malformed} malformados)"
        )
    return legs


def _local(utc_iso: str, iata: str) -> datetime:
    # los *_utc vienen sin zona; Canarias va una hora por detrás de la península
    utc = datetime.fromisoformat(utc_iso).replace(tzinfo=ZoneInfo("UTC"))
    return utc.astimezone(CANARY_TZ if iata in CANARY_IATAS else MADRID_TZ)


def _stderr_error(stderr: str) -> str:
    """Extrae el mensaje del JSON de error que vueling-cli escribe en stderr."""
    try:
        return (json.loads(stderr) or {}).get("error", {}).get("message", "")
    except json.JSONDecodeError:
        return ""
