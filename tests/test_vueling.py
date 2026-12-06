"""Tests offline del cliente de vueling-cli: parseo del JSON y errores."""

import json
import subprocess

import pytest

from tripes import vueling
from tripes.vueling import VuelingError

SHOP = "https://tickets.vueling.com/booking/flightSearch?o=BCN&d=TFN&dd=2026-12-20"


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


def _run(stdout="", stderr="", returncode=0):
    return lambda *a, **k: subprocess.CompletedProcess(a, returncode, stdout, stderr)


def test_parsea_vuelo_con_horas_de_la_peninsula():
    legs = vueling.legs_from_payload({"flights": [_flight()], "shop": {"url": SHOP}})

    leg = legs[0]
    assert leg.airline == "Vueling"
    assert leg.stops == 0
    assert leg.price_eur == 44.99
    assert leg.booking_url == SHOP
    assert leg.departure.isoformat() == "2026-12-20T07:00:00+01:00"


def test_canarias_va_una_hora_por_detras():
    # BCN 10:00 peninsular → TFN 12:40 canaria (11:40 UTC)
    flight = _flight("BCN", "TFN", "2026-12-20T09:00:00", "2026-12-20T12:40:00")
    leg = vueling.legs_from_payload({"flights": [flight]})[0]

    assert leg.departure.isoformat() == "2026-12-20T10:00:00+01:00"
    assert leg.arrival.isoformat() == "2026-12-20T12:40:00+00:00"


def test_sin_vuelos_no_es_error(monkeypatch):
    doc = {"count": 0, "flights": [], "shop": {"url": SHOP}}
    monkeypatch.setattr(vueling.subprocess, "run", _run(stdout=json.dumps(doc)))
    assert vueling.search_flights("MAD", "GMZ", "2026-12-20") == []


def test_error_en_stderr(monkeypatch):
    stderr = json.dumps({"error": {"message": "auth anónima rechazada"}})
    monkeypatch.setattr(vueling.subprocess, "run", _run(stderr=stderr, returncode=1))
    with pytest.raises(VuelingError, match="auth anónima rechazada"):
        vueling.search_flights("BCN", "MAD", "2026-12-20")


def test_todos_malformados_es_error():
    with pytest.raises(VuelingError):
        vueling.legs_from_payload({"flights": [{"origin": "BCN"}]})
