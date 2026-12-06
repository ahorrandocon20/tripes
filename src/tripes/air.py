"""Tramo aéreo: vuelos Ryanair (farfnd) y Vueling (vueling-cli) multi-origen → multi-destino."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

from tripes import vueling
from tripes.models import AirLeg
from tripes.ryanair import RyanairError, RyanFare, one_way_fares

MADRID_TZ = ZoneInfo("Europe/Madrid")
MAX_PARALLEL_ORIGINS = 6
# las llamadas A, B y C corren a la vez: comparten este tope global de farfnd en vuelo
RYANAIR_SLOTS = 8
_RYANAIR_SEMAPHORE = threading.BoundedSemaphore(RYANAIR_SLOTS)


class AirError(RuntimeError):
    """El tramo aéreo no se pudo completar."""


def search_flights(
    origin_iatas: list[str],
    dest_iatas: list[str],
    travel_date: str,
) -> list[AirLeg]:
    """El vuelo más barato por (origen, destino) en la fecha, ordenado por precio.

    farfnd responde por aeropuerto de salida con todos sus destinos, así que
    cada origen cuesta una llamada y el resultado se filtra a los destinos
    pedidos.
    """
    if not origin_iatas or not dest_iatas:
        raise AirError("se necesita al menos un origen y un destino")
    dests = set(dest_iatas)
    unique_origins = list(dict.fromkeys(origin_iatas))
    legs: list[AirLeg] = []

    def _slotted(origin: str) -> list[RyanFare]:
        with _RYANAIR_SEMAPHORE:
            return one_way_fares(origin, travel_date, travel_date, dest_iatas=dests)

    try:
        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_ORIGINS) as pool:
            results = pool.map(_slotted, unique_origins)
            for fares in results:
                legs.extend(_to_air_leg(fare) for fare in fares)
    except RyanairError as e:
        raise AirError(f"el buscador de Ryanair no respondió: {e}") from e
    legs.sort(key=lambda leg: leg.price_eur)
    return legs


def search_vueling(
    pairs: list[tuple[str, str]], travel_date: str
) -> tuple[list[AirLeg], list[str]]:
    """Vuelos Vueling por par (origen, destino), ordenados por precio, y los pares fallidos.

    Todas las rutas van en una sola llamada `vueling batch`, con una sesión
    anónima compartida. Lanza VuelingError solo si fallan todos.
    """
    if not pairs:
        return [], []
    legs, failed = vueling.search_routes(pairs, travel_date)
    if len(failed) == len(pairs):
        raise vueling.VuelingError(f"fallaron las {len(pairs)} rutas: {failed[0]}")
    legs.sort(key=lambda leg: leg.price_eur)
    return legs, failed


def booking_url(fare: RyanFare) -> str:
    """Enlace a la búsqueda de Ryanair con origen, destino y fecha prefillados."""
    return (
        "https://www.ryanair.com/es/es/trip/flights"
        f"?origin={fare.origin_iata}&destination={fare.dest_iata}"
        f"&dateOut={fare.departure:%Y-%m-%d}&adults=1&teens=0&children=0&infants=0"
    )


def _to_air_leg(fare: RyanFare) -> AirLeg:
    # Ryanair es punto a punto: todo vuelo nacional suyo es directo
    return AirLeg(
        origin_iata=fare.origin_iata,
        dest_iata=fare.dest_iata,
        airline="Ryanair",
        departure=_madrid(fare.departure),
        arrival=_madrid(fare.arrival),
        duration_minutes=int((fare.arrival - fare.departure).total_seconds() // 60),
        stops=0,
        price_eur=fare.price_eur,
        currency=fare.currency,
        booking_url=booking_url(fare),
        self_transfer=False,
    )


def _madrid(dt: datetime) -> datetime:
    """farfnd da horas locales sin zona horaria; en vuelos nacionales es España."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=MADRID_TZ)
    return dt.astimezone(MADRID_TZ)
