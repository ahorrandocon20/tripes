"""Casa trenes o buses y vuelos en los tres patrones: tren→vuelo, vuelo→tren y tren→vuelo→tren."""

from __future__ import annotations

from tripes.geo import AirportInfo
from tripes.models import AirLeg, GroundLeg, Option

# En los patrones con tren después del vuelo toleramos pasar la noche en la
# ciudad de escala, pero no más de un día entero esperando el tren.
MAX_REVERSE_WAIT_MINUTES = 24 * 60


def combine_forward(
    direct_iatas: set[str],
    candidates: dict[str, AirportInfo],
    ground_by_city: dict[str, list[GroundLeg]],
    flights: list[AirLeg],
    margin_minutes: int,
) -> list[Option]:
    """Tren hasta la ciudad del vuelo y luego vuelo al destino.

    Un tren es válido para un vuelo si llega con margen: llegada_del_tren +
    traslado estación→aeropuerto + `margin_minutes` ≤ salida_del_vuelo.
    Los vuelos que salen de los aeropuertos del propio origen son opciones
    directas y no llevan tramo terrestre.
    """
    options: list[Option] = []

    for flight in flights:
        if flight.origin_iata in direct_iatas:
            options.append(
                Option(
                    total_eur=flight.price_eur,
                    pattern="direct",
                    ground=None,
                    transfer_minutes=None,
                    transfer_cost_eur=None,
                    air=flight,
                    ground2=None,
                    transfer2_minutes=None,
                    transfer2_cost_eur=None,
                    gap_minutes=None,
                    gap2_minutes=None,
                )
            )
            continue

        info = candidates.get(flight.origin_iata)
        if info is None:
            continue

        needed_after_train = margin_minutes + info.transfer_minutes
        valid = [
            ground
            for ground in ground_by_city.get(info.renfe_city, [])
            if (flight.departure - ground.arrival).total_seconds() / 60
            >= needed_after_train
        ]
        if not valid:
            continue

        cheapest = min(valid, key=lambda ground: ground.price_eur)
        gap = int((flight.departure - cheapest.arrival).total_seconds() // 60)
        options.append(
            Option(
                total_eur=cheapest.price_eur + flight.price_eur + info.transfer_cost_eur,
                pattern="ground_air",
                ground=cheapest,
                transfer_minutes=info.transfer_minutes,
                transfer_cost_eur=info.transfer_cost_eur,
                air=flight,
                ground2=None,
                transfer2_minutes=None,
                transfer2_cost_eur=None,
                gap_minutes=gap,
                gap2_minutes=None,
            )
        )

    options.sort(key=lambda option: option.total_eur)
    return options


def combine_reverse(
    candidates: dict[str, AirportInfo],
    ground_by_city: dict[str, list[GroundLeg]],
    flights: list[AirLeg],
    margin_minutes: int,
) -> list[Option]:
    """Vuelo a una ciudad con estación y luego tren al destino final.

    Los trenes pueden salir el mismo día o la mañana siguiente: el colchón
    mínimo sigue aplicando y la espera total no puede pasar de un día
    (MAX_REVERSE_WAIT_MINUTES).
    """
    options: list[Option] = []

    for flight in flights:
        info = candidates.get(flight.dest_iata)
        if info is None:
            continue

        valid = [
            ground
            for ground in ground_by_city.get(info.renfe_city, [])
            if _gap_ok(flight, ground, info, margin_minutes)
        ]
        if not valid:
            continue

        cheapest = min(valid, key=lambda ground: ground.price_eur)
        gap2 = int((cheapest.departure - flight.arrival).total_seconds() // 60)
        options.append(
            Option(
                total_eur=flight.price_eur + info.transfer_cost_eur + cheapest.price_eur,
                pattern="air_ground",
                ground=cheapest,
                transfer_minutes=info.transfer_minutes,
                transfer_cost_eur=info.transfer_cost_eur,
                air=flight,
                ground2=None,
                transfer2_minutes=None,
                transfer2_cost_eur=None,
                gap_minutes=None,
                gap2_minutes=gap2,
            )
        )

    options.sort(key=lambda option: option.total_eur)
    return options


def combine_triple(
    fwd_candidates: dict[str, AirportInfo],
    rev_candidates: dict[str, AirportInfo],
    ground_by_city: dict[str, list[GroundLeg]],
    ground_back: dict[str, list[GroundLeg]],
    flights: list[AirLeg],
    margin_minutes: int,
) -> list[Option]:
    """Tren hasta el aeropuerto de salida, vuelo, y tren del aeropuerto de llegada al destino.

    De cada lado se toma el tren más barato que encaja: el primero llega con
    colchón antes del vuelo; el segundo sale tras aterrizar, con el mismo
    colchón y el tope de 24 h del patrón vuelo→tren.
    """
    options: list[Option] = []

    for flight in flights:
        out_info = fwd_candidates.get(flight.origin_iata)
        in_info = rev_candidates.get(flight.dest_iata)
        if out_info is None or in_info is None:
            continue

        trains_out = [
            ground
            for ground in ground_by_city.get(out_info.renfe_city, [])
            if (flight.departure - ground.arrival).total_seconds() / 60
            >= margin_minutes + out_info.transfer_minutes
        ]
        if not trains_out:
            continue

        trains_in = [
            ground
            for ground in ground_back.get(in_info.renfe_city, [])
            if _gap_ok(flight, ground, in_info, margin_minutes)
        ]
        if not trains_in:
            continue

        train_out = min(trains_out, key=lambda ground: ground.price_eur)
        train_in = min(trains_in, key=lambda ground: ground.price_eur)
        gap = int((flight.departure - train_out.arrival).total_seconds() // 60)
        gap2 = int((train_in.departure - flight.arrival).total_seconds() // 60)
        options.append(
            Option(
                total_eur=(
                    train_out.price_eur
                    + out_info.transfer_cost_eur
                    + flight.price_eur
                    + in_info.transfer_cost_eur
                    + train_in.price_eur
                ),
                pattern="ground_air_ground",
                ground=train_out,
                transfer_minutes=out_info.transfer_minutes,
                transfer_cost_eur=out_info.transfer_cost_eur,
                air=flight,
                ground2=train_in,
                transfer2_minutes=in_info.transfer_minutes,
                transfer2_cost_eur=in_info.transfer_cost_eur,
                gap_minutes=gap,
                gap2_minutes=gap2,
            )
        )

    options.sort(key=lambda option: option.total_eur)
    return options


def pair_trips(outbound: list[Option], returns: list[Option], top: int) -> list[tuple[Option, Option, float]]:
    """Empareja ida y vuelta como patas independientes, por total del viaje.

    Los N viajes más baratos solo usan las N mejores opciones de cada pata
    (si una pata peor entrara en un top-N, cambiarla por la mejor daría un
    viaje más barato ya en la lista), así que basta ese corte por pata.
    """
    if top <= 0:
        return []
    pairs = [
        (out, ret, out.total_eur + ret.total_eur)
        for out in outbound[:top]
        for ret in returns[:top]
    ]
    pairs.sort(key=lambda p: (p[2], p[0].gap_minutes or 0, p[0].gap2_minutes or 0, p[1].gap2_minutes or 0))
    return pairs[:top]


def arrives_on(option: Option, travel_date: str) -> bool:
    """True si el último tramo de la opción llega al destino en la fecha pedida."""
    legs = [leg for leg in (option.ground, option.air, option.ground2) if leg is not None]
    final_arrival = max(leg.arrival for leg in legs)
    return final_arrival.strftime("%Y-%m-%d") == travel_date


def _gap_ok(flight: AirLeg, ground: GroundLeg, info: AirportInfo, margin_minutes: int) -> bool:
    needed = margin_minutes + info.transfer_minutes
    gap = (ground.departure - flight.arrival).total_seconds() / 60
    return needed <= gap <= MAX_REVERSE_WAIT_MINUTES
