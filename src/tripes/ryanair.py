"""Tramo aéreo Ryanair: cliente del endpoint público farfnd de ryanair.com.

farfnd es el "fare finder" de la propia web de Ryanair: una petición por
aeropuerto de salida devuelve la tarifa más barata por destino en una
ventana de fechas, en JSON y sin autenticación. Es un endpoint no oficial:
puede cambiar de forma o desaparecer sin previo aviso.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime

import httpx

BASE_URL = "https://www.ryanair.com/api/farfnd/v4/oneWayFares"
MARKET = "es-es"
CURRENCY = "EUR"
TIMEOUT_SECONDS = 20.0
ATTEMPTS = 2
RETRY_PAUSE_SECONDS = 1.0


class RyanairError(RuntimeError):
    """El endpoint de Ryanair no respondió de forma utilizable."""


@dataclass(frozen=True)
class RyanFare:
    """La tarifa más barata de Ryanair para un (origen, destino, fecha)."""

    origin_iata: str
    dest_iata: str
    departure: datetime  # hora local del aeropuerto, sin zona horaria
    arrival: datetime
    flight_number: str
    price_eur: float
    currency: str
    flight_key: str


def one_way_fares(
    origin_iata: str,
    date_from: str,
    date_to: str,
    dest_iatas: set[str] | None = None,
) -> list[RyanFare]:
    """Tarifas de ida desde un origen en una ventana de fechas (YYYY-MM-DD).

    Una petición por aeropuerto de salida cubre todos sus destinos: Ryanair
    devuelve una fare por destino, la más barata de la ventana, así que el
    coste no crece con el número de destinos.
    """
    params = {
        "departureAirportIataCode": origin_iata,
        "outboundDepartureDateFrom": date_from,
        "outboundDepartureDateTo": date_to,
        "currency": CURRENCY,
        "market": MARKET,
    }
    last_error: Exception | None = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = httpx.get(
                BASE_URL,
                params=params,
                timeout=TIMEOUT_SECONDS,
                headers={"accept": "application/json"},
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as e:
            last_error = e
            if attempt < ATTEMPTS:
                time.sleep(RETRY_PAUSE_SECONDS)
            continue
        return fares_from_payload(payload, dest_iatas)
    raise RyanairError(
        f"Ryanair no respondió para {origin_iata} {date_from}→{date_to}: {last_error}"
    )


def fares_from_payload(payload: dict, dest_iatas: set[str] | None = None) -> list[RyanFare]:
    """Decodifica la respuesta de farfnd; una fila corrupta no tumba el resto."""
    fares: list[RyanFare] = []
    for fare in payload.get("fares") or []:
        out = fare.get("outbound") or {}
        try:
            dest = out["arrivalAirport"]["iataCode"]
            if dest_iatas is not None and dest not in dest_iatas:
                continue
            fares.append(
                RyanFare(
                    origin_iata=out["departureAirport"]["iataCode"],
                    dest_iata=dest,
                    departure=datetime.fromisoformat(out["departureDate"]),
                    arrival=datetime.fromisoformat(out["arrivalDate"]),
                    flight_number=out.get("flightNumber") or "",
                    price_eur=float(out["price"]["value"]),
                    currency=out["price"].get("currencyCode") or CURRENCY,
                    flight_key=out.get("flightKey") or "",
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return fares
