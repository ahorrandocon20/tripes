"""Tests del cliente farfnd de Ryanair: fixtures y monkeypatch, sin red."""

import json
from pathlib import Path

import httpx
import pytest

from tripes.ryanair import RyanairError, fares_from_payload, one_way_fares

FIXTURE = Path(__file__).parent / "fixtures" / "ryanair_mad_3d.json"


def _payload() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_parsea_todas_las_fares():
    fares = fares_from_payload(_payload())
    assert [f.dest_iata for f in fares] == ["BHX", "IBZ", "PMI"]
    assert all(f.origin_iata == "MAD" for f in fares)
    pmi = fares[2]
    assert pmi.price_eur == 21.99
    assert pmi.flight_number == "FR2051"
    assert pmi.departure.isoformat() == "2026-12-19T20:40:00"
    assert pmi.arrival.isoformat() == "2026-12-19T22:10:00"
    assert pmi.currency == "EUR"
    assert pmi.flight_key.startswith("FR~2051~")


def test_filtra_por_destinos():
    fares = fares_from_payload(_payload(), {"IBZ"})
    assert [f.dest_iata for f in fares] == ["IBZ"]


def test_fila_corrupta_se_descarta():
    payload = _payload()
    payload["fares"] = list(payload["fares"]) + [{"outbound": {"arrivalAirport": {}}}]
    assert len(fares_from_payload(payload)) == 3


def test_fallo_de_red_es_ryanair_error(monkeypatch):
    def fake_get(*args, **kwargs):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr("tripes.ryanair.time.sleep", lambda _s: None)
    with pytest.raises(RyanairError):
        one_way_fares("MAD", "2026-12-19", "2026-12-21")
