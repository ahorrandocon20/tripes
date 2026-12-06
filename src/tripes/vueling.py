"""Vuelos Vueling: envuelve `vueling batch` (vueling-cli) y parsea su JSON."""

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


def search_routes(pairs: list[tuple[str, str]], travel_date: str) -> tuple[list[AirLeg], list[str]]:
    """Vuelos directos de Vueling de varios pares (origen, destino) en una fecha.

    Una sola llamada a `vueling batch`: un proceso y una sesión anónima para
    todas las rutas, con su propio tope de rutas en vuelo. Devuelve los vuelos
    y los pares fallidos con su error.
    """
    ensure_vueling_cli()
    routes = ",".join(f"{origin}:{dest}" for origin, dest in pairs)
    cmd = ["vueling", "batch", routes, "-d", travel_date, "--format", "json"]
    try:
        proc = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=SEARCH_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired as e:
        raise VuelingError(
            f"vueling batch ({routes[:40]}… ) no respondió en {SEARCH_TIMEOUT_SECONDS}s"
        ) from e
    except OSError as e:
        raise VuelingError(f"no se pudo ejecutar vueling: {e}") from e

    if proc.returncode != 0:
        # un vueling-cli viejo sin `batch` escribe texto plano ("No such command…")
        hint = _stderr_error(proc.stderr) or (proc.stderr.strip().splitlines() or [""])[0][:120]
        raise VuelingError(f"vueling batch falló (exit {proc.returncode}): {hint or 'fallo desconocido'}")
    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise VuelingError(f"salida no-JSON de vueling batch: {proc.stdout[:200]!r}") from e
    return legs_from_batch(doc)


def legs_from_batch(doc: dict) -> tuple[list[AirLeg], list[str]]:
    """Los vuelos de todas las rutas del lote y la lista de pares fallidos."""
    legs: list[AirLeg] = []
    malformed = 0
    flights_total = 0
    for route in doc.get("routes") or []:
        shop_url = (route.get("shop") or {}).get("url", "")
        flights = route.get("flights") or []
        flights_total += len(flights)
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
    if flights_total and malformed == flights_total:
        raise VuelingError(
            f"ningún vuelo de Vueling se pudo interpretar ({malformed} malformados)"
        )
    failed = [
        f"{entry.get('route') or '?'}: {entry.get('error') or 'sin datos'}"
        for entry in doc.get("failed") or []
    ]
    return legs, failed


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
