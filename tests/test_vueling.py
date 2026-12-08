"""Tests offline del adaptador de vueling-cli: parseo del JSON del lote y errores."""

import json
import subprocess

import pytest

from tripes import vueling
from tripes.vueling import VuelingError

SHOP_MAD = "https://tickets.vueling.com/booking/flightSearch?o=BCN&d=MAD&dd=2026-12-20"
SHOP_TFN = "https://tickets.vueling.com/booking/flightSearch?o=BCN&d=TFN&dd=2026-12-20"


@pytest.fixture(autouse=True)
def _vueling_instalado(monkeypatch):
    monkeypatch.setattr(vueling.shutil, "which", lambda _: "/usr/bin/vueling")


def _flight(origin="BCN", dest="MAD", dep_utc="2026-12-20T06:00:00", arr_utc="2026-12-20T07:25:00"):
    return {
        "flight_number": "VY1000",
        "carrier": "VY",
        "operated_by": "VUELING",
        "origin": origin,
        "destination": dest,
        "departure": "2026-12-20T07:00:00",
        "arrival": "2026-12-20T08:25:00",
        "departure_utc": dep_utc,
        "arrival_utc": arr_utc,
        "duration_minutes": 85,
        "price_eur": 44.99,
        "currency": "EUR",
    }


def _batch_doc():
    return {
        "date": "2026-12-20",
        "adults": 1,
        "count": 2,
        "routes": [
            {
                "origin": "BCN",
                "destination": "MAD",
                "count": 1,
                "flights": [_flight()],
                "shop": {"url": SHOP_MAD},
            },
            {
                "origin": "BCN",
                "destination": "TFN",
                "count": 1,
                "flights": [_flight("BCN", "TFN", "2026-12-20T09:00:00", "2026-12-20T12:40:00")],
                "shop": {"url": SHOP_TFN},
            },
        ],
        "failed": [{"route": "TFN:GMZ", "error": "No valid markets for request."}],
        "retries": [],
    }


def _run(stdout="", stderr="", returncode=0):
    def fake(*a, **k):
        return subprocess.CompletedProcess(a, returncode, stdout, stderr)

    return fake


def test_parsea_vuelos_con_horas_de_la_peninsula_y_canarias():
    legs, failed = vueling.legs_from_batch(_batch_doc())

    peninsula = legs[0]
    assert peninsula.airline == "Vueling"
    assert peninsula.stops == 0
    assert peninsula.price_eur == 44.99
    assert peninsula.booking_url == SHOP_MAD
    assert peninsula.departure.isoformat() == "2026-12-20T07:00:00+01:00"

    # BCN 10:00 peninsular → TFN 12:40 canaria
    canarias = legs[1]
    assert canarias.departure.isoformat() == "2026-12-20T10:00:00+01:00"
    assert canarias.arrival.isoformat() == "2026-12-20T12:40:00+00:00"
    assert canarias.booking_url == SHOP_TFN
    assert failed == ["TFN:GMZ: No valid markets for request."]


def test_sin_vuelos_y_sin_fallidas_no_es_error(monkeypatch):
    doc = {"count": 0, "routes": [], "failed": [], "retries": []}
    monkeypatch.setattr(vueling.subprocess, "run", _run(stdout=json.dumps(doc)))
    assert vueling.search_routes([("MAD", "GMZ")], "2026-12-20") == ([], [])


def test_las_rutas_se_envian_como_lote(monkeypatch):
    cmd_visto = []
    doc = {"count": 0, "routes": [], "failed": [], "retries": []}

    def fake_run(cmd, **k):
        cmd_visto.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps(doc), "")

    monkeypatch.setattr(vueling.subprocess, "run", fake_run)
    vueling.search_routes([("BCN", "MAD"), ("TFN", "GMZ")], "2026-12-20")
    assert cmd_visto == [
        ["vueling", "batch", "BCN:MAD,TFN:GMZ", "-d", "2026-12-20", "--format", "json"]
    ]


def test_error_en_stderr(monkeypatch):
    stderr = json.dumps({"error": {"message": "auth anónima rechazada"}})
    monkeypatch.setattr(vueling.subprocess, "run", _run(stderr=stderr, returncode=1))
    with pytest.raises(VuelingError, match="auth anónima rechazada"):
        vueling.search_routes([("BCN", "MAD")], "2026-12-20")


def test_salida_no_json(monkeypatch):
    monkeypatch.setattr(vueling.subprocess, "run", _run(stdout="boom"))
    with pytest.raises(VuelingError, match="no-JSON"):
        vueling.search_routes([("BCN", "MAD")], "2026-12-20")


def test_todos_malformados_es_error():
    doc = {
        "count": 1,
        "routes": [{"origin": "BCN", "destination": "MAD", "count": 1, "flights": [{"origin": "BCN"}]}],
        "failed": [],
        "retries": [],
    }
    with pytest.raises(VuelingError):
        vueling.legs_from_batch(doc)
