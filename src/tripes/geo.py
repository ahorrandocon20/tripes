"""Lugares de España: aeropuertos con vuelos y ciudades con tren."""

from __future__ import annotations

import csv
import unicodedata
from dataclasses import dataclass
from importlib import resources
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0


class GeoError(RuntimeError):
    """No se pudo resolver un lugar o leer el dataset."""


@dataclass(frozen=True)
class AirportInfo:
    iata: str
    city: str
    lat: float
    lon: float
    renfe_city: str
    transfer_minutes: int
    transfer_cost_eur: float


@dataclass(frozen=True)
class TrainCity:
    """Ciudad con tren de largo/media distancia y sin aeropuerto con vuelos."""

    city: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Place:
    """Un extremo del viaje: ciudad con aeropuertos, o solo con tren."""

    label: str
    lat: float
    lon: float
    iatas: list[str]
    train_only: bool = False


def _normalize(text: str) -> str:
    """Minúsculas sin acentos, para comparar 'A Coruña' con 'a coruna'."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def load_airports() -> list[AirportInfo]:
    path = resources.files("tripes").joinpath("data", "airports_es.csv")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise GeoError(f"no se pudo leer airports_es.csv: {e}") from e

    airports: list[AirportInfo] = []
    for line_no, row in enumerate(csv.DictReader(text.splitlines()), start=2):
        try:
            airports.append(
                AirportInfo(
                    iata=row["iata"].strip(),
                    city=row["city"].strip(),
                    lat=float(row["lat"]),
                    lon=float(row["lon"]),
                    renfe_city=row["renfe_city"].strip(),
                    transfer_minutes=int(row["transfer_minutes"]),
                    transfer_cost_eur=float(row["transfer_cost_eur"]),
                )
            )
        except (KeyError, ValueError) as e:
            raise GeoError(f"fila {line_no} malformada en airports_es.csv ({e}): {row}") from e
    if not airports:
        raise GeoError("airports_es.csv está vacío")
    return airports


def load_train_cities() -> list[TrainCity]:
    path = resources.files("tripes").joinpath("data", "cities_es.csv")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise GeoError(f"no se pudo leer cities_es.csv: {e}") from e

    cities: list[TrainCity] = []
    for line_no, row in enumerate(csv.DictReader(text.splitlines()), start=2):
        try:
            cities.append(
                TrainCity(city=row["city"].strip(), lat=float(row["lat"]), lon=float(row["lon"]))
            )
        except (KeyError, ValueError) as e:
            raise GeoError(f"fila {line_no} malformada en cities_es.csv ({e}): {row}") from e
    return cities


def resolve_place(
    query: str, airports: list[AirportInfo], train_cities: list[TrainCity]
) -> Place:
    """Resuelve 'Alicante', 'ALC' o 'Huesca' a un extremo del viaje."""
    code = query.strip().upper()
    if len(code) == 3:
        by_code = [a for a in airports if a.iata == code]
        if by_code:
            return _airport_place(by_code)

    wanted = _normalize(query)
    by_city = [a for a in airports if _normalize(a.city) == wanted]
    if by_city:
        return _airport_place(by_city)

    for city in train_cities:
        if _normalize(city.city) == wanted:
            return Place(label=city.city, lat=city.lat, lon=city.lon, iatas=[], train_only=True)

    raise GeoError(
        f"no reconozco {query!r}: usa un código IATA (p. ej. ALC), una ciudad de "
        f"src/tripes/data/airports_es.csv o una ciudad con tren de "
        f"src/tripes/data/cities_es.csv"
    )


def resolve_airports(query: str, airports: list[AirportInfo]) -> list[AirportInfo]:
    """Solo aeropuertos: para candidatos de escala (--via), que deben tener vuelos."""
    code = query.strip().upper()
    if len(code) == 3:
        by_code = [a for a in airports if a.iata == code]
        if by_code:
            return by_code

    wanted = _normalize(query)
    by_city = [a for a in airports if _normalize(a.city) == wanted]
    if by_city:
        return by_city

    raise GeoError(
        f"no reconozco {query!r} como ciudad con aeropuerto: usa un código IATA "
        f"o una ciudad de src/tripes/data/airports_es.csv"
    )


def has_rail(place: Place, airports: list[AirportInfo]) -> bool:
    """True si el lugar tiene tren: ciudad solo-tren o aeropuerto propio con estación.

    Decide si tiene sentido buscar aeropuertos alternativos con tren cerca:
    una isla (Tenerife, Mallorca) no genera candidatos aunque la distancia
    los ordene igual.
    """
    return place.train_only or any(a.renfe_city for a in airports if a.iata in place.iatas)


def _airport_place(airports: list[AirportInfo]) -> Place:
    lat = sum(a.lat for a in airports) / len(airports)
    lon = sum(a.lon for a in airports) / len(airports)
    return Place(label=airports[0].city, lat=lat, lon=lon, iatas=[a.iata for a in airports])


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = radians(lat1), radians(lat2)
    dphi = radians(lat2 - lat1)
    dlambda = radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def candidate_airports(
    origin: Place,
    airports: list[AirportInfo],
    exclude_iatas: set[str],
) -> list[tuple[AirportInfo, float]]:
    """Aeropuertos con tren, ordenados por distancia al lugar.

    Solo tienen sentido como candidato los que tienen estación de tren
    (renfe_city no vacío): sin tren no hay tramo terrestre que combinar.
    """
    out: list[tuple[AirportInfo, float]] = []
    for airport in airports:
        if airport.iata in exclude_iatas or not airport.renfe_city:
            continue
        distance = haversine_km(origin.lat, origin.lon, airport.lat, airport.lon)
        out.append((airport, distance))
    out.sort(key=lambda pair: pair[1])
    return out
