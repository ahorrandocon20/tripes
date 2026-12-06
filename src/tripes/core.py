"""Orquestación de búsqueda: validación, resolución y combinación de patas.

Este módulo no sabe nada de typer ni rich: recibe cadenas, lanza ValueError
(fechas), GeoError (lugares) y AirError (vuelos), y devuelve el
payload en dict. Sobre él se apoyan las caras del proyecto: CLI y web.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

from tripes.air import AirError, search_flights, search_vueling
from tripes.alsa import search_bus
from tripes.cache import lookup, store
from tripes.combine import (
    arrives_on,
    combine_forward,
    combine_reverse,
    combine_triple,
    pair_trips,
)
from tripes.geo import (
    AirportInfo,
    GeoError,
    Place,
    candidate_airports,
    has_rail,
    load_airports,
    load_train_cities,
    resolve_airports,
    resolve_place,
)
from tripes.models import AirLeg, GroundLeg, Option
from tripes.renfe import GroundError, search_ground
from tripes.vueling import VuelingError


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _check_date(value: str) -> None:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"fecha inválida {value!r}: se espera YYYY-MM-DD") from None


def _air_search(
    origins: list[str], dests: list[str], date: str, no_cache: bool, with_vueling: bool
) -> list[AirLeg]:
    key = (",".join(origins), ",".join(dests), date)
    cached = None if no_cache else lookup("ryanair", key)
    if cached is None:
        _log(f"buscando vuelos: {len(origins)} salidas → {len(dests)} llegadas…")
        # Un AirError (Ryanair caído) sube tal cual: es fatal para la búsqueda.
        found = search_flights(origins, dests, date)
        cached = [leg.to_dict() for leg in found]
        if not no_cache:
            store("ryanair", key, cached)
    legs = [AirLeg.from_dict(d) for d in cached]
    if with_vueling:
        legs += _vueling_search(origins, dests, date, no_cache)
        legs.sort(key=lambda leg: leg.price_eur)
    return legs


def _vueling_search(
    origins: list[str], dests: list[str], date: str, no_cache: bool
) -> list[AirLeg]:
    """Vuelos Vueling; si Vueling falla se avisa y la búsqueda sigue con Ryanair."""
    key = (",".join(origins), ",".join(dests), date)
    cached = None if no_cache else lookup("vueling", key)
    if cached is None:
        pairs = [(o, d) for o in dict.fromkeys(origins) for d in dict.fromkeys(dests) if o != d]
        _log(f"buscando vuelos Vueling: {len(pairs)} rutas…")
        try:
            found, failed = search_vueling(pairs, date)
        except VuelingError as e:
            _log(f"  sin vuelos Vueling: {e}")
            return []
        for error in failed:
            _log(f"  ruta Vueling sin datos: {error}")
        cached = [leg.to_dict() for leg in found]
        # con rutas fallidas no se cachea: si no, faltarían 6 h
        if not no_cache and not failed:
            store("vueling", key, cached)
    return [AirLeg.from_dict(d) for d in cached]


def _ground_search(
    from_city: str, to_city: str, travel_date: str, no_cache: bool, failures: list[str]
) -> list[GroundLeg] | None:
    """Trenes y buses con tarifa entre dos ciudades; None si fallaron los dos."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        trains = pool.submit(
            _provider_search, "renfe", "trenes", search_ground,
            from_city, to_city, travel_date, no_cache, failures,
        )
        buses = pool.submit(
            _provider_search, "alsa", "buses", search_bus,
            from_city, to_city, travel_date, no_cache, failures,
        )
        results = [trains.result(), buses.result()]
    if all(found is None for found in results):
        return None
    return [leg for found in results if found for leg in found]


def _provider_search(
    provider: str,
    what: str,
    search: Callable[[str, str, str], list[GroundLeg]],
    from_city: str,
    to_city: str,
    travel_date: str,
    no_cache: bool,
    failures: list[str],
) -> list[GroundLeg] | None:
    key = (from_city, to_city, travel_date)
    cached = None if no_cache else lookup(provider, key)
    if cached is None:
        _log(f"buscando {what} {from_city} → {to_city}…")
        try:
            found = search(from_city, to_city, travel_date)
        except GroundError as e:
            _log(f"  sin datos: {e}")
            failures.append(f"{from_city}→{to_city} ({travel_date}): {e}")
            return None
        cached = [leg.to_dict() for leg in found]
        if not no_cache:
            store(provider, key, cached)
    return [GroundLeg.from_dict(d) for d in cached]


def _arriving_on(legs: list[GroundLeg] | None, travel_date: str) -> list[GroundLeg] | None:
    # el último tren tiene que llegar el día pedido, o la opción se descartaría entera
    if legs is None:
        return None
    return [leg for leg in legs if leg.arrival.strftime("%Y-%m-%d") == travel_date]


@dataclass
class LegResult:
    """Todo lo buscado y combinado para una pata (ida o vuelta) del viaje."""

    origin_airports: list[str]
    destination_airports: list[str]
    candidates: list
    reverse_candidates: list
    ground_unavailable: list[str]
    ground_empty: list[str]
    flights_found: int
    options: list


def _search_leg(
    airports: list,
    origin: Place,
    destination: Place,
    from_city: str,
    to_city: str,
    travel_date: str,
    margin_minutes: int,
    via_airports: list,
    top: int,
    no_cache: bool,
    label: str = "",
) -> LegResult:
    """Busca y combina una pata en los tres patrones de tren y avión."""
    tag = f"[{label}] " if label else ""
    origin_iatas = origin.iatas
    dest_iatas = destination.iatas
    excluded = set(origin_iatas) | set(dest_iatas)

    fwd_candidates = candidate_airports(origin, airports, excluded)
    rev_candidates = candidate_airports(destination, airports, excluded)
    for target in (fwd_candidates, rev_candidates):
        for airport in via_airports:
            if airport.iata in excluded or not airport.renfe_city:
                continue
            if not any(airport.iata == c.iata for c, _ in target):
                target.append((airport, float("inf")))
    # sin radio, una isla (Tenerife, Mallorca) tendría todas las estaciones como
    # candidatas aunque ningún tren llega a ella
    if not has_rail(origin, airports):
        fwd_candidates = []
    if not has_rail(destination, airports):
        rev_candidates = []

    _log(
        f"{tag}origen {origin.label}{_codes(origin_iatas)} → "
        f"destino {destination.label}{_codes(dest_iatas)}"
    )
    _log(f"{tag}salidas con tren ({len(fwd_candidates)}): {_names(fwd_candidates)}")
    _log(f"{tag}llegadas con tren ({len(rev_candidates)}): {_names(rev_candidates)}")

    # --- vuelos primero: sus resultados deciden qué trenes merece buscar -----
    # A: [origen + salidas alternativas] → destino   (directos y tren→vuelo)
    # B: origen → [llegadas alternativas]            (vuelo→tren)
    # C: salidas alternativas → llegadas alternativas (tren→vuelo→tren)
    call_a_origins = origin_iatas + [c.iata for c, _ in fwd_candidates]
    if not call_a_origins:
        raise AirError("el origen no tiene aeropuertos")
    flights_a: list[AirLeg] = []
    if dest_iatas:
        flights_a = _air_search(
            call_a_origins, dest_iatas, travel_date, no_cache, with_vueling=True
        )
        _log(f"{tag}{len(flights_a)} vuelos hacia el destino")
    else:
        # destino solo-tren: no hay vuelos "hacia el destino", solo hacia
        # aeropuertos alternativos (vuelo→tren y tren→vuelo→tren)
        _log(f"{tag}destino sin aeropuerto: sin vuelos directos")

    rev_iatas = [c.iata for c, _ in rev_candidates]
    flights_b: list[AirLeg] = []
    if rev_iatas and origin_iatas:
        flights_b = _air_search(origin_iatas, rev_iatas, travel_date, no_cache, with_vueling=True)
        _log(f"{tag}{len(flights_b)} vuelos hacia llegadas alternativas")

    c_origins = [c.iata for c, _ in fwd_candidates]
    flights_c: list[AirLeg] = []
    if c_origins and rev_iatas:
        # sin Vueling: serían salidas × llegadas llamadas, inviable en frío
        flights_c = _air_search(c_origins, rev_iatas, travel_date, no_cache, with_vueling=False)
        _log(f"{tag}{len(flights_c)} vuelos entre aeropuertos alternativos")

    # --- tren y bus directos primero: con los vuelos directos forman el top provisional
    ground_unavailable: list[str] = []
    ground_empty: list[str] = []
    train_only: list[Option] = []
    direct_legs = _arriving_on(
        _ground_search(from_city, to_city, travel_date, no_cache, ground_unavailable), travel_date
    )
    for mode in ("train", "bus"):
        same_mode = [g for g in direct_legs or [] if g.mode == mode]
        if not same_mode:
            continue
        cheapest = min(same_mode, key=lambda g: g.price_eur)
        train_only.append(
            Option(
                total_eur=cheapest.price_eur,
                pattern="ground_only",
                ground=cheapest,
                transfer_minutes=None,
                transfer_cost_eur=None,
                air=None,
                ground2=None,
                transfer2_minutes=None,
                transfer2_cost_eur=None,
                gap_minutes=None,
                gap2_minutes=None,
            )
        )
        _log(f"{tag}{'tren' if mode == 'train' else 'bus'} directo: {cheapest.price_eur}€")

    fwd_by_iata = {c.iata: c for c, _ in fwd_candidates}
    rev_by_iata = {c.iata: c for c, _ in rev_candidates}
    ground_fwd: dict[str, list[GroundLeg]] = {}
    ground_rev: dict[str, list[GroundLeg]] = {}

    def combine_all() -> list[Option]:
        combined = (
            combine_forward(set(origin_iatas), fwd_by_iata, ground_fwd, flights_a, margin_minutes)
            + combine_reverse(rev_by_iata, ground_rev, flights_b, margin_minutes)
            + combine_triple(
                fwd_by_iata, rev_by_iata, ground_fwd, ground_rev, flights_c, margin_minutes
            )
            + train_only
        )
        combined = [option for option in combined if arrives_on(option, travel_date)]
        combined.sort(
            key=lambda option: (
                option.total_eur,
                option.gap_minutes or 0,
                option.gap2_minutes or 0,
            )
        )
        return combined

    # --- resto de trenes y buses, de la ciudad con el vuelo más barato a la más cara ---
    # Ningún tren ni bus baja de 0 €: vuelo + traslado es el mínimo de toda ruta por esa
    # ciudad, así que si ya no entra en el top no hace falta pedir su tren ni su bus.
    jobs: list[tuple[float, bool, AirportInfo]] = []
    for info, _dist in fwd_candidates:
        prices = [f.price_eur for f in flights_a + flights_c if f.origin_iata == info.iata]
        if prices:
            jobs.append((min(prices) + info.transfer_cost_eur, True, info))
    for info, _dist in rev_candidates:
        prices = [f.price_eur for f in flights_b + flights_c if f.dest_iata == info.iata]
        if prices:
            jobs.append((min(prices) + info.transfer_cost_eur, False, info))
    jobs.sort(key=lambda job: job[0])

    options = combine_all()
    for done, (floor, outbound, info) in enumerate(jobs):
        if top > 0 and len(options) >= top and floor > options[top - 1].total_eur:
            _log(
                f"{tag}{len(jobs) - done} ciudades sin buscar tren ni bus: "
                f"su vuelo ya no entra en el top {top}"
            )
            break
        if outbound:
            legs = _ground_search(from_city, info.renfe_city, travel_date, no_cache, ground_unavailable)
            if legs is None:
                continue
            if legs:
                ground_fwd[info.renfe_city] = legs
            else:
                ground_empty.append(f"{info.iata} ({info.renfe_city})")
        else:
            legs = _arriving_on(
                _ground_search(info.renfe_city, to_city, travel_date, no_cache, ground_unavailable),
                travel_date,
            )
            if legs is None:
                continue
            if legs:
                ground_rev[info.renfe_city] = legs
            else:
                ground_empty.append(f"{info.iata} ({info.renfe_city})")
        options = combine_all()
    _log(
        f"{tag}{len(ground_fwd)} ciudades con tren o bus de salida · "
        f"{len(ground_rev)} con tren o bus de llegada"
    )

    return LegResult(
        origin_airports=origin_iatas,
        destination_airports=dest_iatas,
        candidates=fwd_candidates,
        reverse_candidates=rev_candidates,
        ground_unavailable=ground_unavailable,
        ground_empty=ground_empty,
        flights_found=len(flights_a) + len(flights_b) + len(flights_c),
        options=options,
    )


def build_trip(
    from_city: str,
    to_city: str,
    date: str,
    return_date: str | None = None,
    margin_minutes: int = 150,
    via: list[str] | None = None,
    top: int = 10,
    no_cache: bool = False,
) -> dict:
    """Ejecuta una búsqueda completa (ida o ida+vuelta) y devuelve el payload.

    Los fallos por ciudad de Renfe no son fatales: quedan en
    `ground_unavailable`. Los que abortan la búsqueda suben como excepción:
    ValueError (fechas), GeoError (lugares) y AirError (vuelos).
    """
    _check_date(date)
    if return_date:
        _check_date(return_date)
        if datetime.strptime(return_date, "%Y-%m-%d") < datetime.strptime(date, "%Y-%m-%d"):
            raise ValueError(f"la vuelta ({return_date}) no puede ser anterior a la ida ({date})")

    airports = load_airports()
    train_cities = load_train_cities()
    origin = resolve_place(from_city, airports, train_cities)
    destination = resolve_place(to_city, airports, train_cities)

    via_airports = []
    for extra in via or []:
        try:
            via_airports.extend(resolve_airports(extra, airports))
        except GeoError as e:
            _log(f"aviso: candidato extra {extra} ignorado ({e})")
    via_airports = [a for a in via_airports if a.renfe_city]

    leg_out = _search_leg(
        airports, origin, destination, origin.label, destination.label, date,
        margin_minutes, via_airports, top, no_cache,
        label="ida" if return_date else "",
    )

    if not return_date:
        payload = _leg_payload(leg_out)
        payload.update(
            {
                "trip": "one_way",
                "from": origin.label,
                "to": destination.label,
                "date": date,
                "passengers": {"adults": 1},
                "margin_minutes": margin_minutes,
                "total_options": len(leg_out.options),
                "count": min(len(leg_out.options), top),
                "options": [option.to_dict() for option in leg_out.options[:top]],
            }
        )
        return payload

    leg_ret = _search_leg(
        airports, destination, origin, destination.label, origin.label, return_date,
        margin_minutes, via_airports, top, no_cache, label="vuelta",
    )
    pairs = pair_trips(leg_out.options, leg_ret.options, top)

    return {
        "trip": "round_trip",
        "from": origin.label,
        "to": destination.label,
        "departure_date": date,
        "return_date": return_date,
        "passengers": {"adults": 1},
        "margin_minutes": margin_minutes,
        "outbound": _leg_payload(leg_out),
        "return": _leg_payload(leg_ret),
        "count": len(pairs),
        "options": [
            {
                "total_eur": round(total, 2),
                "outbound": out.to_dict(),
                "return": ret.to_dict(),
            }
            for out, ret, total in pairs
        ],
    }


def _codes(iatas: list[str]) -> str:
    return f" [{','.join(iatas)}]" if iatas else " [solo tren]"


def _names(candidates: list) -> str:
    return ", ".join(f"{c.iata}/{c.renfe_city}" for c, _ in candidates) or "ninguna"


def _candidate(airport, dist: float) -> dict:
    return {
        "iata": airport.iata,
        "renfe_city": airport.renfe_city,
        "distance_km": None if dist == float("inf") else round(dist),
    }


def _leg_payload(leg: LegResult) -> dict:
    return {
        "origin_airports": leg.origin_airports,
        "destination_airports": leg.destination_airports,
        "candidates": [_candidate(c, dist) for c, dist in leg.candidates],
        "reverse_candidates": [_candidate(c, dist) for c, dist in leg.reverse_candidates],
        "ground_unavailable": leg.ground_unavailable,
        "ground_empty": leg.ground_empty,
        "flights_found": leg.flights_found,
    }
