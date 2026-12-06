"""Tests offline del cliente de alsa-cli: parseo del JSON y mapa de estaciones."""

import pytest

from tripes import alsa
from tripes.renfe import GroundError

PAYLOAD = {
    "count": 3,
    "buses": [
        {
            "departure": "2026-12-20T09:00:00+01:00",
            "arrival": "2026-12-20T10:10:00+01:00",
            "duration_minutes": 70,
            "transfers": 0,
            "service_type": "Comfort",
            "available": True,
            "cheapest_price_eur": 3.5,
        },
        {
            "departure": "2026-12-20T11:00:00+01:00",
            "arrival": "2026-12-20T12:10:00+01:00",
            "duration_minutes": 70,
            "transfers": 0,
            "service_type": "Comfort",
            "available": False,
            "cheapest_price_eur": 2.0,
        },
        {
            "departure": "2026-12-20T13:00:00+01:00",
            "arrival": "2026-12-20T14:10:00+01:00",
            "duration_minutes": 70,
            "transfers": 1,
            "service_type": "Supra",
            "available": True,
            "cheapest_price_eur": None,
        },
    ],
    "shop": {"url": "https://www.alsa.es/checkout"},
}


def test_parsea_solo_buses_con_plaza_y_precio():
    legs = alsa.legs_from_payload(PAYLOAD, "Alicante", "Murcia")

    assert len(legs) == 1
    leg = legs[0]
    assert leg.mode == "bus"
    assert leg.price_eur == 3.5
    assert leg.service == "Alsa Comfort"
    assert leg.from_city == "Alicante" and leg.to_city == "Murcia"
    assert leg.shop_url == "https://www.alsa.es/checkout"


def test_todos_malformados_es_error():
    roto = {"buses": [{"available": True, "cheapest_price_eur": 5.0}]}
    with pytest.raises(GroundError):
        alsa.legs_from_payload(roto, "Alicante", "Murcia")


def test_ciudad_sin_estacion_no_pregunta_a_alsa(monkeypatch):
    def no_llamar(*args, **kwargs):
        raise AssertionError("no debería ejecutar alsa-cli")

    monkeypatch.setattr(alsa.subprocess, "run", no_llamar)
    assert alsa.search_bus("Puertollano", "Madrid", "2026-12-20") == []


def test_mapa_de_estaciones_corrige_las_que_alsa_resuelve_mal():
    ids = alsa.station_ids()
    assert ids["Girona"] == "9065"  # por nombre, Alsa elige el aeropuerto
    assert ids["Castelló de la Plana"] == "9079"
    assert "Puertollano" not in ids
