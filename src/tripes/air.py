"""Tramo aéreo: búsquedas fli (Google Flights) multi-origen → multi-destino."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fli.models import (
    Airport,
    FlightSearchFilters,
    FlightSegment,
    PassengerInfo,
    SeatType,
    SortBy,
)
from fli.search import SearchFlights

from tripes.models import AirLeg

MADRID_TZ = ZoneInfo("Europe/Madrid")
MAX_AIRPORTS_PER_CALL = 8


class AirError(RuntimeError):
    """El tramo aéreo no se pudo completar."""


def available_airport(iata: str) -> bool:
    """True si fli conoce el aeropuerto (su enum Airport viene del CSV de fli)."""
    return hasattr(Airport, iata)


def search_flights(
    origin_iatas: list[str],
    dest_iatas: list[str],
    travel_date: str,
) -> list[AirLeg]:
    """Vuelos entre varios orígenes y varios destinos, más baratos primero.

    Google Flights acepta listas de aeropuertos en ambos extremos y cada
    resultado lleva sus aeropuertos reales, así que luego se puede atribuir
    a su ciudad. Se pide en bloques de 8 por lado.
    """
    if not origin_iatas or not dest_iatas:
        raise AirError("se necesita al menos un origen y un destino")

    origins = _airports(origin_iatas)
    dests = _airports(dest_iatas)
    searcher = SearchFlights()
    legs: list[AirLeg] = []

    for o_start in range(0, len(origins), MAX_AIRPORTS_PER_CALL):
        for d_start in range(0, len(dests), MAX_AIRPORTS_PER_CALL):
            o_chunk = origins[o_start : o_start + MAX_AIRPORTS_PER_CALL]
            # un aeropuerto puede ser candidato en ambos extremos (p. ej.
            # VLC saliendo de Alicante y llegando a Huesca): en el mismo
            # chunk solo puede estar en un lado o fli lo rechaza
            d_chunk = [
                d for d in dests[d_start : d_start + MAX_AIRPORTS_PER_CALL]
                if d not in set(o_chunk)
            ]
            if not d_chunk:
                continue
            filters = FlightSearchFilters(
                passenger_info=PassengerInfo(adults=1),
                flight_segments=[
                    FlightSegment(
                        departure_airport=[[o, 0] for o in o_chunk],
                        arrival_airport=[[d, 0] for d in d_chunk],
                        travel_date=travel_date,
                    )
                ],
                seat_type=SeatType.ECONOMY,
                sort_by=SortBy.CHEAPEST,
            )
            try:
                results = searcher.search(filters, currency="EUR")
            except Exception as e:
                raise AirError(
                    f"Google Flights rechazó la búsqueda ({type(e).__name__}): {e}. "
                    "Puede ser un bloqueo temporal por IP: prueba más tarde o desde otra red."
                ) from e
            for result in results or []:
                legs.append(_to_air_leg(result, searcher))

    legs.sort(key=lambda leg: leg.price_eur)
    return legs


def _airports(iatas: list[str]) -> list[Airport]:
    resolved: list[Airport] = []
    for iata in iatas:
        airport = getattr(Airport, iata, None)
        if airport is None:
            raise AirError(f"fli no conoce el aeropuerto {iata}")
        resolved.append(airport)
    return resolved


def _to_air_leg(result, searcher: SearchFlights) -> AirLeg:
    first, last = result.legs[0], result.legs[-1]
    try:
        booking_url = searcher.build_flight_booking_url(result, currency="EUR")
    except Exception:  # noqa: BLE001 — el contrato de fli es "nunca lanza", cinturón por si cambia
        # El enlace de compra es accesorio: el precio sigue siendo válido sin él.
        booking_url = ""
    return AirLeg(
        origin_iata=first.departure_airport.name,
        dest_iata=last.arrival_airport.name,
        airline=result.primary_airline_name or getattr(first.airline, "value", ""),
        departure=_madrid(first.departure_datetime),
        arrival=_madrid(last.arrival_datetime),
        duration_minutes=result.duration,
        stops=result.stops,
        price_eur=float(result.price),
        currency=result.currency,
        booking_url=booking_url,
        self_transfer=bool(result.self_transfer),
    )


def _madrid(dt: datetime) -> datetime:
    """fli devuelve horas locales sin zona horaria; en vuelos nacionales es España."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=MADRID_TZ)
    return dt.astimezone(MADRID_TZ)
