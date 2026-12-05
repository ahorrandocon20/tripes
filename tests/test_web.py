"""Tests de la cara web con las costuras de core mockeadas, sin red."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from tripes.air import AirError
from tripes.models import AirLeg, GroundLeg
from tripes.renfe import GroundError
from tripes.web import app as web_app

TZ = ZoneInfo("Europe/Madrid")


@pytest.fixture(autouse=True)
def _cache_aislada(monkeypatch, tmp_path):
    # las cachés de Ryanair y Renfe viven en XDG_CACHE_HOME: aisladas por ejecución
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))


@pytest.fixture()
def client():
    return TestClient(web_app)


def _flight(origin="MAD", dest="PMI", price=21.99, dep=(6, 0), arr=(7, 30)) -> AirLeg:
    return AirLeg(
        origin_iata=origin,
        dest_iata=dest,
        airline="Ryanair",
        departure=datetime(2026, 12, 21, *dep, tzinfo=TZ),
        arrival=datetime(2026, 12, 21, *arr, tzinfo=TZ),
        duration_minutes=90,
        stops=0,
        price_eur=price,
        currency="EUR",
        booking_url="https://www.ryanair.com/es/es/trip/flights?origin=" + origin,
        self_transfer=False,
    )


def _train(arr=(12, 0), price=76.90) -> GroundLeg:
    return GroundLeg(
        from_city="Madrid",
        to_city="Santiago de Compostela",
        service="Alvia",
        departure=datetime(2026, 12, 20, 8, 0, tzinfo=TZ),
        arrival=datetime(2026, 12, 20, *arr, tzinfo=TZ),
        duration_minutes=240,
        changes=0,
        price_eur=price,
        shop_url="https://www.renfe.com/",
    )


def test_index_devuelve_la_pagina(client):
    assert "tripes" in client.get("/").text


def test_tren_mas_vuelo_con_total(client, monkeypatch):
    """El caso insignia: tren Madrid→Santiago + Ryanair SCQ→TFS con total."""
    vistas = []

    def fake_flights(origins, dests, date):
        vistas.append((sorted(origins), sorted(dests), date))
        return [
            AirLeg(
                origin_iata="SCQ",
                dest_iata="TFS",
                airline="Ryanair",
                departure=datetime(2026, 12, 20, 18, 25, tzinfo=TZ),
                arrival=datetime(2026, 12, 20, 20, 15, tzinfo=TZ),
                duration_minutes=110,
                stops=0,
                price_eur=32.47,
                currency="EUR",
                booking_url="https://www.ryanair.com/",
                self_transfer=False,
            )
        ]

    def fake_ground(from_city, to_city, date):
        if to_city == "Santiago de Compostela":
            return [_train()]
        return []

    monkeypatch.setattr("tripes.core.search_flights", fake_flights)
    monkeypatch.setattr("tripes.core.search_ground", fake_ground)

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Tenerife", "date": "2026-12-20"},
    )
    assert res.status_code == 200
    data = res.json()
    # el lado de salida incluye Santiago (SCQ), no solo los aeropuertos de Madrid
    assert "SCQ" in vistas[0][0]
    assert set(vistas[0][1]) == {"TFN", "TFS"}
    assert data["count"] == 1
    option = data["options"][0]
    assert option["pattern"] == "ground_air"
    assert option["total_eur"] == pytest.approx(114.37)
    assert option["ground"]["to_city"] == "Santiago de Compostela"
    assert option["air"]["origin_iata"] == "SCQ"


def test_vuelo_directo_sin_tren(client, monkeypatch):
    monkeypatch.setattr("tripes.core.search_flights", lambda *a, **k: [_flight()])
    monkeypatch.setattr("tripes.core.search_ground", lambda *a, **k: [])

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-21"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["flights_found"] == 1
    assert data["options"][0]["pattern"] == "direct"
    assert data["options"][0]["total_eur"] == pytest.approx(21.99)


def test_renfe_caido_no_tumba_la_busqueda(client, monkeypatch):
    """Sin renfe-cli la web degrada: vuelos visibles y aviso en ground_unavailable."""

    def boom(*args, **kwargs):
        raise GroundError("renfe-cli no está instalado")

    monkeypatch.setattr(
        "tripes.core.search_flights",
        lambda *a, **k: [_flight(dep=(9, 0), arr=(10, 30))],
    )
    monkeypatch.setattr("tripes.core.search_ground", boom)

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-22"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["options"][0]["pattern"] == "direct"
    assert data["ground_unavailable"]


def test_ryanair_caido_es_502(client, monkeypatch):
    def boom(*args, **kwargs):
        raise AirError("el buscador de Ryanair no respondió")

    monkeypatch.setattr("tripes.core.search_flights", boom)
    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-23"},
    )
    assert res.status_code == 502
    assert "error" in res.json()


def test_errores_de_entrada(client):
    body = {"origin": "Madrid", "destination": "Mallorca", "date": "21-12-2026"}
    assert client.post("/api/search", json=body).status_code == 422
    body = {"origin": "narnia", "destination": "Mallorca", "date": "2026-12-21"}
    assert client.post("/api/search", json=body).status_code == 422
    body = {"origin": "Madrid", "destination": "Madrid", "date": "2026-12-21"}
    assert client.post("/api/search", json=body).status_code == 422
