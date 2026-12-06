"""Tests offline de la combinadora: ambos patrones, colchones y totales."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from tripes.combine import (
    arrives_on,
    combine_forward,
    combine_reverse,
    combine_triple,
    pair_trips,
)
from tripes.geo import AirportInfo
from tripes.models import AirLeg, GroundLeg, Option

TZ = ZoneInfo("Europe/Madrid")
NOON = datetime(2026, 12, 21, 12, 0, tzinfo=TZ)

SCQ = AirportInfo(
    iata="SCQ",
    city="Santiago de Compostela",
    lat=42.9,
    lon=-8.41,
    renfe_city="Santiago de Compostela",
    transfer_minutes=45,
    transfer_cost_eur=5.0,
)

VLC = AirportInfo(
    iata="VLC",
    city="Valencia",
    lat=39.49,
    lon=-0.48,
    renfe_city="Valencia",
    transfer_minutes=40,
    transfer_cost_eur=4.0,
)


def _ground(arrival, price=80.0):
    return GroundLeg(
        from_city="Alicante",
        to_city="Santiago de Compostela",
        service="0001",
        departure=arrival - timedelta(hours=6),
        arrival=arrival,
        duration_minutes=360,
        changes=1,
        price_eur=price,
        shop_url="https://renfe.example",
    )


def _train_home(departure, price=20.8):
    return GroundLeg(
        from_city="Valencia",
        to_city="Alicante",
        service="14124",
        departure=departure,
        arrival=departure + timedelta(hours=2, minutes=28),
        duration_minutes=148,
        changes=0,
        price_eur=price,
        shop_url="https://renfe.example",
    )


def _flight(departure, price=30.0, origin="SCQ", dest="TFS"):
    return AirLeg(
        origin_iata=origin,
        dest_iata=dest,
        airline="Ryanair",
        departure=departure,
        arrival=departure + timedelta(hours=3),
        duration_minutes=180,
        stops=0,
        price_eur=price,
        currency="EUR",
        booking_url="https://google.example",
        self_transfer=False,
    )


def _flight_in(arrival, price=112.0, dest="VLC"):
    departure = arrival - timedelta(hours=2, minutes=55)
    return AirLeg(
        origin_iata="TFN",
        dest_iata=dest,
        airline="Vueling",
        departure=departure,
        arrival=arrival,
        duration_minutes=175,
        stops=0,
        price_eur=price,
        currency="EUR",
        booking_url="https://google.example",
        self_transfer=False,
    )


# --- patrón tren→vuelo ------------------------------------------------------


def test_combo_suma_tren_traslado_y_vuelo():
    tren = _ground(NOON, price=80.0)
    vuelo = _flight(NOON + timedelta(minutes=45 + 150 + 30), price=30.0)

    opciones = combine_forward(set(), {"SCQ": SCQ}, {"Santiago de Compostela": [tren]}, [vuelo], 150)

    assert len(opciones) == 1
    assert opciones[0].total_eur == 80.0 + 5.0 + 30.0
    assert opciones[0].pattern == "ground_air"
    assert opciones[0].gap_minutes == 45 + 150 + 30


def test_rechaza_combinacion_sin_colchon():
    tren = _ground(NOON)
    vuelo = _flight(NOON + timedelta(minutes=100))

    opciones = combine_forward(set(), {"SCQ": SCQ}, {"Santiago de Compostela": [tren]}, [vuelo], 150)

    assert opciones == []


def test_elige_el_tren_mas_barato_que_encaja():
    caro = _ground(NOON - timedelta(minutes=30), price=120.0)
    barato = _ground(NOON, price=80.0)
    vuelo = _flight(NOON + timedelta(minutes=45 + 150 + 30), price=30.0)

    opciones = combine_forward(
        set(), {"SCQ": SCQ}, {"Santiago de Compostela": [caro, barato]}, [vuelo], 150
    )

    assert len(opciones) == 1
    assert opciones[0].ground.price_eur == 80.0


def test_vuelo_directo_va_solo_y_es_su_propio_total():
    vuelo = _flight(NOON, price=60.0, origin="ALC")

    opciones = combine_forward({"ALC"}, {"SCQ": SCQ}, {}, [vuelo], 150)

    assert len(opciones) == 1
    assert opciones[0].ground is None
    assert opciones[0].pattern == "direct"
    assert opciones[0].total_eur == 60.0


def test_ordena_de_mas_barato_a_mas_caro():
    combo = _flight(NOON + timedelta(minutes=45 + 150 + 30), price=30.0)
    directo = _flight(NOON, price=100.0, origin="ALC")
    tren = _ground(NOON, price=80.0)

    opciones = combine_forward(
        {"ALC"}, {"SCQ": SCQ}, {"Santiago de Compostela": [tren]}, [combo, directo], 150
    )

    assert [o.total_eur for o in opciones] == [100.0, 115.0]


# --- patrón vuelo→tren ------------------------------------------------------


def test_reverse_suma_vuelo_traslado_y_tren():
    vuelo = _flight_in(datetime(2026, 12, 21, 12, 40, tzinfo=TZ), price=36.0)
    tren = _train_home(datetime(2026, 12, 21, 16, 0, tzinfo=TZ))

    opciones = combine_reverse({"VLC": VLC}, {"Valencia": [tren]}, [vuelo], 150)

    assert len(opciones) == 1
    assert opciones[0].total_eur == 36.0 + 4.0 + 20.8
    assert opciones[0].pattern == "air_ground"
    assert opciones[0].gap2_minutes == 200


def test_reverse_permite_el_tren_de_la_manana_siguiente():
    vuelo = _flight_in(datetime(2026, 12, 21, 23, 40, tzinfo=TZ))
    tren = _train_home(datetime(2026, 12, 22, 6, 45, tzinfo=TZ))

    opciones = combine_reverse({"VLC": VLC}, {"Valencia": [tren]}, [vuelo], 150)

    assert len(opciones) == 1
    assert opciones[0].gap2_minutes == 425


def test_reverse_rechaza_esperas_de_mas_de_24_horas():
    vuelo = _flight_in(datetime(2026, 12, 21, 12, 40, tzinfo=TZ))
    tren = _train_home(datetime(2026, 12, 23, 13, 0, tzinfo=TZ))

    opciones = combine_reverse({"VLC": VLC}, {"Valencia": [tren]}, [vuelo], 150)

    assert opciones == []


def test_reverse_rechaza_sin_colchon():
    vuelo = _flight_in(datetime(2026, 12, 21, 12, 40, tzinfo=TZ))
    tren = _train_home(datetime(2026, 12, 21, 14, 0, tzinfo=TZ))

    opciones = combine_reverse({"VLC": VLC}, {"Valencia": [tren]}, [vuelo], 150)

    assert opciones == []


def test_reverse_elige_el_tren_mas_barato_que_encaja():
    vuelo = _flight_in(datetime(2026, 12, 21, 12, 40, tzinfo=TZ), price=36.0)
    caro = _train_home(datetime(2026, 12, 21, 16, 0, tzinfo=TZ), price=60.0)
    barato = _train_home(datetime(2026, 12, 21, 17, 0, tzinfo=TZ), price=20.0)

    opciones = combine_reverse({"VLC": VLC}, {"Valencia": [caro, barato]}, [vuelo], 150)

    assert len(opciones) == 1
    assert opciones[0].ground.price_eur == 20.0


# --- tren → vuelo → tren: el patrón triple ------------------------------------

ZAZ = AirportInfo(
    iata="ZAZ",
    city="Zaragoza",
    lat=41.67,
    lon=-1.04,
    renfe_city="Zaragoza",
    transfer_minutes=50,
    transfer_cost_eur=5.0,
)


def _train(departure, arrival, from_city, to_city, price):
    return GroundLeg(
        from_city=from_city,
        to_city=to_city,
        service="0002",
        departure=departure,
        arrival=arrival,
        duration_minutes=120,
        changes=0,
        price_eur=price,
        shop_url="https://renfe.example",
    )


def _hop(departure, arrival, origin="VLC", dest="ZAZ", price=40.0):
    return AirLeg(
        origin_iata=origin,
        dest_iata=dest,
        airline="X",
        departure=departure,
        arrival=arrival,
        duration_minutes=110,
        stops=0,
        price_eur=price,
        currency="EUR",
        booking_url="https://google.example",
        self_transfer=False,
    )


def test_triple_suma_y_encaja_por_los_dos_lados():
    tren_out = _train(
        datetime(2026, 12, 21, 7, 0, tzinfo=TZ), datetime(2026, 12, 21, 10, 0, tzinfo=TZ),
        "Alicante", "Valencia", 10.0,
    )
    vuelo = _hop(datetime(2026, 12, 21, 13, 10, tzinfo=TZ), datetime(2026, 12, 21, 15, 0, tzinfo=TZ))
    tren_in = _train(
        datetime(2026, 12, 21, 18, 30, tzinfo=TZ), datetime(2026, 12, 21, 20, 30, tzinfo=TZ),
        "Zaragoza", "Huesca", 5.0,
    )

    opciones = combine_triple(
        {"VLC": VLC}, {"ZAZ": ZAZ},
        {"Valencia": [tren_out]}, {"Zaragoza": [tren_in]},
        [vuelo], 150,
    )

    assert len(opciones) == 1
    assert opciones[0].pattern == "ground_air_ground"
    assert opciones[0].total_eur == 10.0 + 4.0 + 40.0 + 5.0 + 5.0
    assert opciones[0].gap_minutes == 190  # 150 de colchón + 40 de traslado
    assert opciones[0].gap2_minutes == 210  # 150 de colchón + 50 de traslado


def test_triple_rechaza_sin_colchon_antes_del_vuelo():
    tren_out = _train(
        datetime(2026, 12, 21, 8, 30, tzinfo=TZ), datetime(2026, 12, 21, 11, 0, tzinfo=TZ),
        "Alicante", "Valencia", 10.0,
    )  # llega 11:00, el vuelo sale 13:10: faltan 10 min de colchón
    vuelo = _hop(datetime(2026, 12, 21, 13, 10, tzinfo=TZ), datetime(2026, 12, 21, 15, 0, tzinfo=TZ))
    tren_in = _train(
        datetime(2026, 12, 21, 18, 30, tzinfo=TZ), datetime(2026, 12, 21, 20, 30, tzinfo=TZ),
        "Zaragoza", "Huesca", 5.0,
    )

    opciones = combine_triple(
        {"VLC": VLC}, {"ZAZ": ZAZ},
        {"Valencia": [tren_out]}, {"Zaragoza": [tren_in]},
        [vuelo], 150,
    )

    assert opciones == []


def test_triple_rechaza_sin_colchon_despues_del_vuelo():
    tren_out = _train(
        datetime(2026, 12, 21, 7, 0, tzinfo=TZ), datetime(2026, 12, 21, 10, 0, tzinfo=TZ),
        "Alicante", "Valencia", 10.0,
    )
    vuelo = _hop(datetime(2026, 12, 21, 13, 10, tzinfo=TZ), datetime(2026, 12, 21, 15, 0, tzinfo=TZ))
    tren_in = _train(
        datetime(2026, 12, 21, 17, 0, tzinfo=TZ), datetime(2026, 12, 21, 19, 0, tzinfo=TZ),
        "Zaragoza", "Huesca", 5.0,
    )  # sale a las 17:00 y hacen falta 200 min tras aterrizar

    opciones = combine_triple(
        {"VLC": VLC}, {"ZAZ": ZAZ},
        {"Valencia": [tren_out]}, {"Zaragoza": [tren_in]},
        [vuelo], 150,
    )

    assert opciones == []


def test_triple_toma_el_tren_mas_barato_de_cada_lado():
    caro_out = _train(
        datetime(2026, 12, 21, 6, 0, tzinfo=TZ), datetime(2026, 12, 21, 9, 0, tzinfo=TZ),
        "Alicante", "Valencia", 50.0,
    )
    barato_out = _train(
        datetime(2026, 12, 21, 7, 0, tzinfo=TZ), datetime(2026, 12, 21, 10, 0, tzinfo=TZ),
        "Alicante", "Valencia", 10.0,
    )
    vuelo = _hop(datetime(2026, 12, 21, 13, 10, tzinfo=TZ), datetime(2026, 12, 21, 15, 0, tzinfo=TZ))
    caro_in = _train(
        datetime(2026, 12, 21, 18, 30, tzinfo=TZ), datetime(2026, 12, 21, 20, 30, tzinfo=TZ),
        "Zaragoza", "Huesca", 20.0,
    )
    barato_in = _train(
        datetime(2026, 12, 21, 19, 0, tzinfo=TZ), datetime(2026, 12, 21, 21, 0, tzinfo=TZ),
        "Zaragoza", "Huesca", 5.0,
    )

    opciones = combine_triple(
        {"VLC": VLC}, {"ZAZ": ZAZ},
        {"Valencia": [caro_out, barato_out]}, {"Zaragoza": [caro_in, barato_in]},
        [vuelo], 150,
    )

    assert len(opciones) == 1
    assert opciones[0].ground.price_eur == 10.0
    assert opciones[0].ground2.price_eur == 5.0


def test_triple_rechaza_mas_de_24_horas_hasta_el_segundo_tren():
    tren_out = _train(
        datetime(2026, 12, 21, 7, 0, tzinfo=TZ), datetime(2026, 12, 21, 10, 0, tzinfo=TZ),
        "Alicante", "Valencia", 10.0,
    )
    vuelo = _hop(datetime(2026, 12, 21, 13, 10, tzinfo=TZ), datetime(2026, 12, 21, 15, 0, tzinfo=TZ))
    tren_in = _train(
        datetime(2026, 12, 23, 16, 0, tzinfo=TZ), datetime(2026, 12, 23, 18, 0, tzinfo=TZ),
        "Zaragoza", "Huesca", 5.0,
    )

    opciones = combine_triple(
        {"VLC": VLC}, {"ZAZ": ZAZ},
        {"Valencia": [tren_out]}, {"Zaragoza": [tren_in]},
        [vuelo], 150,
    )

    assert opciones == []


# --- solo tren: el tren directo compite sin avión ----------------------------

def test_ground_only_option_has_no_flight():
    """El patrón ground_only se crea en core.py, no en combine; aquí
    verificamos que Option lo representa sin reventar to_dict."""
    opt = Option(
        total_eur=44.45,
        pattern="ground_only",
        ground=GroundLeg(
            from_city="Alicante",
            to_city="Madrid",
            service="05063",
            departure=datetime(2026, 12, 21, 5, 50, tzinfo=TZ),
            arrival=datetime(2026, 12, 21, 8, 23, tzinfo=TZ),
            duration_minutes=153,
            changes=0,
            price_eur=44.45,
            shop_url="https://renfe.example",
        ),
        transfer_minutes=None,
        transfer_cost_eur=None,
        air=None,
    )
    d = opt.to_dict()
    assert d["pattern"] == "ground_only"
    assert d["air"] is None
    assert d["ground"]["from_city"] == "Alicante"
    assert d["total_eur"] == 44.45


# --- ida + vuelta: emparejado de patas independientes -----------------------

def _direct(price, dep_hour=12):
    departure = datetime(2026, 12, 30, dep_hour, 0, tzinfo=TZ)
    air = AirLeg(
        origin_iata="ALC",
        dest_iata="TFN",
        airline="X",
        departure=departure,
        arrival=departure + timedelta(hours=3),
        duration_minutes=180,
        stops=0,
        price_eur=price,
        currency="EUR",
        booking_url="https://google.example",
        self_transfer=False,
    )
    return Option(
        total_eur=price,
        pattern="direct",
        ground=None,
        transfer_minutes=None,
        transfer_cost_eur=None,
        air=air,
        gap_minutes=None,
    )


def test_pair_trips_ordena_por_total_del_viaje():
    ida = [_direct(100.0), _direct(80.0)]
    vuelta = [_direct(60.0), _direct(40.0)]

    viajes = pair_trips(ida, vuelta, top=2)

    assert [v[2] for v in viajes] == [120.0, 140.0]
    assert viajes[0][0].total_eur == 80.0 and viajes[0][1].total_eur == 40.0


def test_pair_trips_solo_usa_el_top_de_cada_pata():
    ida = [_direct(100.0), _direct(90.0), _direct(10.0)]  # el 10 va fuera del top-2
    vuelta = [_direct(20.0), _direct(500.0)]

    viajes = pair_trips(ida, vuelta, top=2)

    assert all(viaje[0].total_eur != 10.0 for viaje in viajes)
    assert len(viajes) == 2


def test_pair_trips_con_una_pata_vacia_no_hay_viajes():
    assert pair_trips([_direct(100.0)], [], top=3) == []
    assert pair_trips([], [_direct(100.0)], top=3) == []


# --- fecha de llegada: el último tramo llega el día pedido ------------------

def test_arrives_on_acepta_llegar_el_mismo_dia():
    assert arrives_on(_direct(50.0, dep_hour=17), "2026-12-30")


def test_arrives_on_descarta_aterrizar_pasada_la_medianoche():
    # sale el 30 a las 23:00 y aterriza el 31 a las 02:00
    assert not arrives_on(_direct(50.0, dep_hour=23), "2026-12-30")


def test_arrives_on_mira_el_ultimo_tren_no_el_vuelo():
    vuelo = _flight_in(datetime(2026, 12, 30, 21, 0, tzinfo=TZ))
    tren = _train_home(datetime(2026, 12, 30, 23, 0, tzinfo=TZ))  # llega a las 01:28
    opcion = Option(
        total_eur=0.0,
        pattern="air_ground",
        ground=tren,
        transfer_minutes=40,
        transfer_cost_eur=4.0,
        air=vuelo,
    )
    assert not arrives_on(opcion, "2026-12-30")
