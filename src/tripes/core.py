"""Orquestación de búsqueda: validación, resolución y combinación de patas.

Este módulo no sabe nada de typer ni rich: recibe cadenas, lanza ValueError
(fechas), GeoError (lugares) y AirError (vuelos), y devuelve el
payload en dict. Sobre él se apoyan las caras del proyecto: CLI y web.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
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

# Ryanair (unión de A, B y C) y el terrestre directo; Vueling va en su propio hilo
AIR_PHASE_WORKERS = 2
# ciudades del bucle terrestre por tanda; renfe-cli espacia él solo a 1 búsqueda/s
GROUND_CHUNK = 3
GROUND_WORKERS = 3


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _check_date(value: str) -> None:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"fecha inválida {value!r}: se espera YYYY-MM-DD") from None


def _ryanair_by_origin(
    origins: list[str], all_dests: list[str], date: str, no_cache: bool
) -> dict[str, list[AirLeg]]:
    """Tarifas Ryanair por aeropuerto de salida, sin recortar por destino.

    farfnd responde por origen con la más barata a cada destino: una petición
    (y una entrada de caché) por origen sirve a las llamadas A, B y C, que
    filtran por destino en cliente. Un AirError (Ryanair caído) sube tal
    cual: es fatal para la búsqueda.
    """
    by_origin: dict[str, list[AirLeg]] = {}
    missing: list[str] = []
    for origin in dict.fromkeys(origins):
        cached = None if no_cache else lookup("ryanair", (origin, date))
        if cached is None:
            missing.append(origin)
        else:
            by_origin[origin] = [AirLeg.from_dict(d) for d in cached]
    if missing:
        _log(f"buscando vuelos: {len(missing)} aeropuertos de salida…")
        found = search_flights(missing, all_dests, date)
        for leg in found:
            by_origin.setdefault(leg.origin_iata, []).append(leg)
        if not no_cache:
            for origin in missing:
                store(
                    "ryanair", (origin, date), [leg.to_dict() for leg in by_origin.get(origin, [])]
                )
    return by_origin


def _legs_for(
    by_origin: dict[str, list[AirLeg]], origins: list[str], dests: list[str]
) -> list[AirLeg]:
    """Las piernas de una llamada (A, B o C) a partir de las tarifas por origen."""
    if not origins or not dests:
        return []
    wanted = set(dests)
    legs = [
        leg
        for origin in dict.fromkeys(origins)
        for leg in by_origin.get(origin, [])
        if leg.dest_iata in wanted
    ]
    legs.sort(key=lambda leg: leg.price_eur)
    return legs


def _settle(future: Future, work: Callable[[], object]) -> None:
    """Entrega el resultado (o la excepción) de `work` al future, desde su hilo."""
    try:
        future.set_result(work())
    except BaseException as e:  # noqa: BLE001 — se reentrega vía future.result()
        future.set_exception(e)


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

    # --- aire y terrestre directo, en paralelo entre sí -----------------------
    # A: [origen + salidas alternativas] → destino   (directos y tren→vuelo)
    # B: origen → [llegadas alternativas]            (vuelo→tren)
    # C: salidas alternativas → llegadas alternativas (tren→vuelo→tren)
    # Ryanair pide una petición por aeropuerto (la unión de A, B y C) y el
    # tren/bus directo va a la vez. Vueling corre en su propio hilo: las tandas
    # de trenes empiezan con los vuelos de Ryanair ya en la mano y mezclan los
    # de Vueling cuando aterrizan.
    call_a_origins = origin_iatas + [c.iata for c, _ in fwd_candidates]
    if not call_a_origins:
        raise AirError("el origen no tiene aeropuertos")
    rev_iatas = [c.iata for c, _ in rev_candidates]
    c_origins = [c.iata for c, _ in fwd_candidates]
    need_a = bool(dest_iatas)
    need_b = bool(rev_iatas and origin_iatas)
    need_c = bool(c_origins and rev_iatas)

    def vueling_a_y_b() -> tuple[list[AirLeg], list[AirLeg]]:
        # en serie dentro de su hilo: así las dos llamadas comparten el tope
        # de rutas en vuelo de `search_vueling`
        legs_a = (
            _vueling_search(call_a_origins, dest_iatas, travel_date, no_cache)
            if need_a
            else []
        )
        legs_b = (
            _vueling_search(origin_iatas, rev_iatas, travel_date, no_cache)
            if need_b
            else []
        )
        return legs_a, legs_b

    ground_unavailable: list[str] = []
    ground_empty: list[str] = []
    ryanair_origins = list(
        dict.fromkeys(
            (origin_iatas if need_a or need_b else [])
            + (c_origins if need_a or need_c else [])
        )
    )
    vueling_future: Future | None = None
    if need_a or need_b:
        vueling_future = Future()
        vueling_future.set_running_or_notify_cancel()
        thread = threading.Thread(
            target=_settle, args=(vueling_future, vueling_a_y_b), name="vueling", daemon=True
        )
        thread.start()
    with ThreadPoolExecutor(max_workers=AIR_PHASE_WORKERS, thread_name_prefix="air") as pool:
        ryanair = (
            pool.submit(
                _ryanair_by_origin, ryanair_origins,
                [a.iata for a in airports], travel_date, no_cache,
            )
            if ryanair_origins
            else None
        )
        direct = pool.submit(
            _ground_search, from_city, to_city, travel_date, no_cache, ground_unavailable
        )
        by_origin = ryanair.result() if ryanair else {}
        direct_legs = _arriving_on(direct.result(), travel_date)
    flights_a: list[AirLeg] = _legs_for(by_origin, call_a_origins, dest_iatas)
    flights_b: list[AirLeg] = _legs_for(by_origin, origin_iatas, rev_iatas)
    flights_c: list[AirLeg] = _legs_for(by_origin, c_origins, rev_iatas)

    # --- tren y bus directos: con los vuelos directos forman el top provisional
    train_only: list[Option] = []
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

    attempted: set[tuple[bool, str]] = set()

    def _fetch_ground(outbound: bool, info: AirportInfo) -> None:
        attempted.add((outbound, info.renfe_city))
        if outbound:
            legs = _ground_search(from_city, info.renfe_city, travel_date, no_cache, ground_unavailable)
            if legs is None:
                return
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
                return
            if legs:
                ground_rev[info.renfe_city] = legs
            else:
                ground_empty.append(f"{info.iata} ({info.renfe_city})")

    # --- resto de trenes y buses, de la ciudad con el vuelo más barato a la más cara ---
    # Ningún tren ni bus baja de 0 €: vuelo + traslado es el mínimo de toda ruta por esa
    # ciudad, así que si ya no entra en el top no hace falta pedir su tren ni su bus.
    def _build_jobs() -> list[tuple[float, bool, AirportInfo]]:
        jobs: list[tuple[float, bool, AirportInfo]] = []
        for info, _dist in fwd_candidates:
            if (True, info.renfe_city) in attempted:
                continue
            prices = [f.price_eur for f in flights_a + flights_c if f.origin_iata == info.iata]
            if prices:
                jobs.append((min(prices) + info.transfer_cost_eur, True, info))
        for info, _dist in rev_candidates:
            if (False, info.renfe_city) in attempted:
                continue
            prices = [f.price_eur for f in flights_b + flights_c if f.dest_iata == info.iata]
            if prices:
                jobs.append((min(prices) + info.transfer_cost_eur, False, info))
        jobs.sort(key=lambda job: job[0])
        return jobs

    options = combine_all()
    jobs = _build_jobs()
    index = 0
    # Las tandas arrancan aunque Vueling siga volando: sus vuelos solo pueden
    # AÑADIR ciudades y BAJAR suelos, así que con los de Ryanair nunca se busca
    # de menos. La poda espera al merge para no saltarse una ciudad cuyo vuelo
    # barato aún no está en la lista.
    while index < len(jobs) or vueling_future is not None:
        if vueling_future is not None and (vueling_future.done() or index >= len(jobs)):
            vueling_a, vueling_b = vueling_future.result()
            vueling_future = None
            flights_a += vueling_a
            flights_b += vueling_b
            for legs in (flights_a, flights_b):
                if legs:
                    legs.sort(key=lambda leg: leg.price_eur)
            # sin tandas nuevas, options nacería sin los vuelos de Vueling
            options = combine_all()
            jobs = _build_jobs()
            index = 0
            continue
        if index >= len(jobs):
            break
        chunk = jobs[index : index + GROUND_CHUNK]
        # jobs van por suelo ascendente: si el más barato de la tanda ya no
        # entra en el top, ninguno de los que quedan podría entrar
        if (
            vueling_future is None
            and top > 0
            and len(options) >= top
            and chunk[0][0] > options[top - 1].total_eur
        ):
            _log(
                f"{tag}{len(jobs) - index} ciudades sin buscar tren ni bus: "
                f"su vuelo ya no entra en el top {top}"
            )
            break
        with ThreadPoolExecutor(
            max_workers=min(GROUND_WORKERS, len(chunk)), thread_name_prefix="ground"
        ) as pool:
            # se recogen los futures: un bug en _fetch_ground no puede quedarse tragado
            pending = [pool.submit(_fetch_ground, outbound, info) for _floor, outbound, info in chunk]
            for future in pending:
                future.result()
        index += len(chunk)
        options = combine_all()

    if dest_iatas:
        _log(f"{tag}{len(flights_a)} vuelos hacia el destino")
    else:
        # destino solo-tren: no hay vuelos "hacia el destino", solo hacia
        # aeropuertos alternativos (vuelo→tren y tren→vuelo→tren)
        _log(f"{tag}destino sin aeropuerto: sin vuelos directos")
    if rev_iatas and origin_iatas:
        _log(f"{tag}{len(flights_b)} vuelos hacia llegadas alternativas")
    if c_origins and rev_iatas:
        # sin Vueling: serían salidas × llegadas llamadas, inviable en frío
        _log(f"{tag}{len(flights_c)} vuelos entre aeropuertos alternativos")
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
    top: int = 3,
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
