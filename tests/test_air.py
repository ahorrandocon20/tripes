"""Tests del adaptador air→Ryanair y Vueling, sin red."""

from datetime import datetime

import pytest

from tripes.air import AirError, _to_air_leg, search_flights, search_vueling
from tripes.ryanair import RyanairError, RyanFare
from tripes.vueling import VuelingError


def _fare(origin="MAD", dest="PMI", price=30.0) -> RyanFare:
    return RyanFare(
        origin_iata=origin,
        dest_iata=dest,
        departure=datetime.fromisoformat("2026-12-19T20:40"),
        arrival=datetime.fromisoformat("2026-12-19T22:10"),
        flight_number="FR2051",
        price_eur=price,
        currency="EUR",
        flight_key="FR~2051~",
    )


def test_to_air_leg():
    leg = _to_air_leg(_fare())
    assert leg.airline == "Ryanair"
    assert leg.stops == 0
    assert leg.duration_minutes == 90
    assert leg.self_transfer is False
    assert leg.departure.tzinfo is not None
    assert leg.booking_url == (
        "https://www.ryanair.com/es/es/trip/flights"
        "?origin=MAD&destination=PMI&dateOut=2026-12-19&adults=1&teens=0&children=0&infants=0"
    )


def test_search_flights_ordena_y_filtra(monkeypatch):
    llamadas = []

    def fake_one_way(origin, date_from, date_to, dest_iatas=None):
        llamadas.append((origin, date_from, date_to, dest_iatas))
        if origin == "MAD":
            fares = [_fare("MAD", "PMI", 40.0), _fare("MAD", "BHX", 15.0)]
        else:
            fares = [_fare("ALC", "PMI", 30.0)]
        # el cliente real también filtra por destinos: el fake respeta el contrato
        return [f for f in fares if dest_iatas is None or f.dest_iata in dest_iatas]

    monkeypatch.setattr("tripes.air.one_way_fares", fake_one_way)
    legs = search_flights(["MAD", "ALC"], ["PMI"], "2026-12-19")
    assert [leg.price_eur for leg in legs] == [30.0, 40.0]
    assert all(leg.dest_iata == "PMI" for leg in legs)
    # una llamada por origen con ventana de un día y los destinos como conjunto
    assert [(c[0], c[1], c[2]) for c in llamadas] == [
        ("MAD", "2026-12-19", "2026-12-19"),
        ("ALC", "2026-12-19", "2026-12-19"),
    ]
    assert llamadas[0][3] == {"PMI"}


def test_search_flights_exige_origen_y_destino():
    with pytest.raises(AirError):
        search_flights([], ["PMI"], "2026-12-19")
    with pytest.raises(AirError):
        search_flights(["MAD"], [], "2026-12-19")


def test_ryanair_error_se_convierte_en_air_error(monkeypatch):
    def fake_one_way(*args, **kwargs):
        raise RyanairError("boom")

    monkeypatch.setattr("tripes.air.one_way_fares", fake_one_way)
    with pytest.raises(AirError):
        search_flights(["MAD"], ["PMI"], "2026-12-19")


def _vy(origin, dest, price):
    return _to_air_leg(_fare(origin, dest, price))


def test_search_vueling_ordena_y_aparta_los_pares_fallidos(monkeypatch):
    vistas = []

    def fake_search_routes(pairs, date):
        vistas.append((pairs, date))
        return [_vy("BCN", "PMI", 20.0), _vy("MAD", "PMI", 50.0)], ["MAD:TFN: timeout"]

    monkeypatch.setattr("tripes.air.vueling.search_routes", fake_search_routes)
    legs, failed = search_vueling([("MAD", "PMI"), ("BCN", "PMI"), ("MAD", "TFN")], "2026-12-19")
    assert [leg.price_eur for leg in legs] == [20.0, 50.0]
    assert failed == ["MAD:TFN: timeout"]
    # todos los pares van en una sola llamada de lote
    assert len(vistas) == 1
    assert ("MAD", "TFN") in vistas[0][0]


def test_search_vueling_todos_fallidos_es_error(monkeypatch):
    monkeypatch.setattr(
        "tripes.air.vueling.search_routes", lambda pairs, date: ([], ["MAD:PMI: auth rechazada"])
    )
    with pytest.raises(VuelingError):
        search_vueling([("MAD", "PMI")], "2026-12-19")


def test_search_vueling_sin_pares_no_llama(monkeypatch):
    def no_llamar(pairs, date):
        raise AssertionError("sin pares no debería llamar a vueling")

    monkeypatch.setattr("tripes.air.vueling.search_routes", no_llamar)
    assert search_vueling([], "2026-12-19") == ([], [])
