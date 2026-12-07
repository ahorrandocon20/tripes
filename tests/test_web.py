"""Tests de la cara web con las costuras de core mockeadas, sin red."""

import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from tripes.air import AirError
from tripes.models import AirLeg, GroundLeg
from tripes.renfe import GroundError
from tripes.vueling import VuelingError
from tripes.web import app as web_app

TZ = ZoneInfo("Europe/Madrid")


@pytest.fixture(autouse=True)
def _cache_aislada(monkeypatch, tmp_path):
    # las cachés de Ryanair y Renfe viven en XDG_CACHE_HOME: aisladas por ejecución
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))


@pytest.fixture(autouse=True)
def _sin_alsa(monkeypatch):
    # sin red: los tests que quieren buses lo sobrescriben
    monkeypatch.setattr("tripes.core.search_bus", lambda *a, **k: [])


@pytest.fixture(autouse=True)
def _sin_vueling(monkeypatch):
    # sin red: los tests que quieren Vueling lo sobrescriben
    monkeypatch.setattr("tripes.core.search_vueling", lambda *a, **k: ([], []))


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
    res = client.get("/")
    assert res.status_code == 200
    assert "tripes" in res.text.lower()


def test_places_trae_aeropuertos_y_ciudades_de_tren(client):
    places = client.get("/api/places").json()
    by_name = {p["name"]: p for p in places}
    assert by_name["Alicante"]["iata"] == "ALC"
    assert by_name["Toledo"]["iata"] is None
    assert all(isinstance(p["lat"], float) for p in places)


def test_stream_manda_progreso_y_resultado(client, monkeypatch):
    monkeypatch.setattr("tripes.core.search_flights", lambda *a, **k: [_flight()])
    monkeypatch.setattr("tripes.core.search_ground", lambda *a, **k: [])

    res = client.post(
        "/api/search/stream",
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-21"},
    )
    assert res.status_code == 200
    events = [block.split("\n") for block in res.text.strip().split("\n\n")]
    names = [lines[0].removeprefix("event: ") for lines in events]
    assert "log" in names
    assert names[-1] == "result"
    assert '"pattern": "direct"' in events[-1][1]


def test_stream_valida_antes_de_abrir(client):
    body = {"origin": "narnia", "destination": "Mallorca", "date": "2026-12-21"}
    assert client.post("/api/search/stream", json=body).status_code == 422


def test_stream_ryanair_caido_llega_como_evento(client, monkeypatch):
    def boom(*args, **kwargs):
        raise AirError("el buscador de Ryanair no respondió")

    monkeypatch.setattr("tripes.core.search_flights", boom)
    res = client.post(
        "/api/search/stream",
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-23"},
    )
    assert res.status_code == 200
    assert "event: error" in res.text
    assert "Ryanair" in res.text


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
    # una sola petición Ryanair por aeropuerto (la unión de A, B y C): el lado
    # de salida incluye Santiago (SCQ), no solo los aeropuertos de Madrid
    assert len(vistas) == 1
    assert "SCQ" in vistas[0][0]
    assert {"TFN", "TFS"} <= set(vistas[0][1])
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
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-21"},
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


def test_solo_vale_llegar_el_dia_pedido(client, monkeypatch):
    """Tenerife→Alicante el 4: fuera el directo que aterriza pasada la medianoche y sin trenes del 5."""
    fechas_tren = []

    def fake_flights(origins, dests, date):
        # una sola llamada con todos los aeropuertos: el directo a ALC y la
        # alternativa por VLC
        return [
            _flight(origin="TFN", dest="ALC", price=20.0),
            _flight(origin="TFN", dest="VLC", price=30.0),
        ]

    def fake_ground(from_city, to_city, date):
        fechas_tren.append(date)
        if from_city != "Valencia":
            return []
        tarde = GroundLeg(
            from_city="Valencia",
            to_city="Alicante",
            service="Intercity",
            departure=datetime(2027, 1, 4, 18, 0, tzinfo=TZ),
            arrival=datetime(2027, 1, 4, 20, 30, tzinfo=TZ),
            duration_minutes=150,
            changes=0,
            price_eur=25.0,
            shop_url="https://www.renfe.com/",
        )
        noche = GroundLeg(
            from_city="Valencia",
            to_city="Alicante",
            service="Intercity",
            departure=datetime(2027, 1, 4, 22, 30, tzinfo=TZ),
            arrival=datetime(2027, 1, 5, 0, 50, tzinfo=TZ),
            duration_minutes=140,
            changes=0,
            price_eur=10.0,
            shop_url="https://www.renfe.com/",
        )
        return [tarde, noche]

    def _flight(origin, dest, price):
        dep, arr = ((23, 0), (1, 0)) if dest == "ALC" else ((9, 0), (12, 0))
        return AirLeg(
            origin_iata=origin,
            dest_iata=dest,
            airline="Ryanair",
            departure=datetime(2027, 1, 4, *dep, tzinfo=TZ),
            arrival=datetime(2027, 1, 5 if dest == "ALC" else 4, *arr, tzinfo=TZ),
            duration_minutes=120,
            stops=0,
            price_eur=price,
            currency="EUR",
            booking_url="https://www.ryanair.com/",
            self_transfer=False,
        )

    monkeypatch.setattr("tripes.core.search_flights", fake_flights)
    monkeypatch.setattr("tripes.core.search_ground", fake_ground)

    res = client.post(
        "/api/search",
        json={"origin": "Tenerife", "destination": "Alicante", "date": "2027-01-04"},
    )
    assert res.status_code == 200
    data = res.json()
    assert set(fechas_tren) == {"2027-01-04"}
    assert all(o["pattern"] != "direct" for o in data["options"])
    vuelta = next(o for o in data["options"] if o["air"]["dest_iata"] == "VLC")
    # el tren de 10 € llega el 5: gana el de 25 € que llega el 4
    assert vuelta["ground"]["price_eur"] == pytest.approx(25.0)


def _bus(price=30.0) -> GroundLeg:
    return GroundLeg(
        from_city="Madrid",
        to_city="Santiago de Compostela",
        service="Alsa Supra",
        departure=datetime(2026, 12, 20, 7, 0, tzinfo=TZ),
        arrival=datetime(2026, 12, 20, 12, 30, tzinfo=TZ),
        duration_minutes=330,
        changes=0,
        price_eur=price,
        shop_url="https://www.alsa.es/",
        mode="bus",
    )


def _scq_flight() -> AirLeg:
    return AirLeg(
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


def _solo_a_santiago(leg):
    return lambda from_city, to_city, date: [leg] if to_city == "Santiago de Compostela" else []


def test_bus_mas_barato_gana_al_tren(client, monkeypatch):
    monkeypatch.setattr("tripes.core.search_flights", lambda *a, **k: [_scq_flight()])
    monkeypatch.setattr("tripes.core.search_ground", _solo_a_santiago(_train()))
    monkeypatch.setattr("tripes.core.search_bus", _solo_a_santiago(_bus(30.0)))

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Tenerife", "date": "2026-12-20"},
    )
    assert res.status_code == 200
    option = res.json()["options"][0]
    assert option["pattern"] == "ground_air"
    assert option["ground"]["mode"] == "bus"
    # 30 € de bus + 5 € de traslado + 32,47 € de vuelo
    assert option["total_eur"] == pytest.approx(67.47)


def test_alsa_caido_no_tumba_la_busqueda(client, monkeypatch):
    def boom(*args, **kwargs):
        raise GroundError("alsa-cli no está instalado")

    monkeypatch.setattr("tripes.core.search_flights", lambda *a, **k: [_scq_flight()])
    monkeypatch.setattr("tripes.core.search_ground", _solo_a_santiago(_train()))
    monkeypatch.setattr("tripes.core.search_bus", boom)

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Tenerife", "date": "2026-12-20"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["options"][0]["ground"]["mode"] == "train"
    assert data["options"][0]["total_eur"] == pytest.approx(114.37)
    assert any("alsa-cli" in failure for failure in data["ground_unavailable"])


def test_solo_bus_y_solo_tren_salen_por_separado(client, monkeypatch):
    bus = GroundLeg(
        from_city="Alicante",
        to_city="Murcia",
        service="Alsa Comfort",
        departure=datetime(2026, 12, 20, 9, 0, tzinfo=TZ),
        arrival=datetime(2026, 12, 20, 10, 10, tzinfo=TZ),
        duration_minutes=70,
        changes=0,
        price_eur=3.5,
        shop_url="https://www.alsa.es/",
        mode="bus",
    )
    tren = GroundLeg(
        from_city="Alicante",
        to_city="Murcia",
        service="Cercanías",
        departure=datetime(2026, 12, 20, 9, 0, tzinfo=TZ),
        arrival=datetime(2026, 12, 20, 10, 20, tzinfo=TZ),
        duration_minutes=80,
        changes=0,
        price_eur=5.6,
        shop_url="https://www.renfe.com/",
    )
    directo = ("Alicante", "Murcia")
    monkeypatch.setattr("tripes.core.search_flights", lambda *a, **k: [])
    monkeypatch.setattr("tripes.core.search_ground", lambda f, t, d: [tren] if (f, t) == directo else [])
    monkeypatch.setattr("tripes.core.search_bus", lambda f, t, d: [bus] if (f, t) == directo else [])

    res = client.post(
        "/api/search",
        json={"origin": "Alicante", "destination": "Murcia", "date": "2026-12-20"},
    )
    assert res.status_code == 200
    solos = [o for o in res.json()["options"] if o["pattern"] == "ground_only"]
    assert [(o["ground"]["mode"], o["total_eur"]) for o in solos] == [("bus", 3.5), ("train", 5.6)]


def _vy_flight(dest="PMI", price=15.0) -> AirLeg:
    return AirLeg(
        origin_iata="MAD",
        dest_iata=dest,
        airline="Vueling",
        departure=datetime(2026, 12, 21, 9, 0, tzinfo=TZ),
        arrival=datetime(2026, 12, 21, 10, 20, tzinfo=TZ),
        duration_minutes=80,
        stops=0,
        price_eur=price,
        currency="EUR",
        booking_url="https://tickets.vueling.com/",
        self_transfer=False,
    )


def test_vueling_mas_barato_gana_a_ryanair(client, monkeypatch):
    pares = []

    def fake_vueling(pairs, date):
        pares.extend(pairs)
        return [_vy_flight()], []

    monkeypatch.setattr("tripes.core.search_flights", lambda *a, **k: [_flight()])
    monkeypatch.setattr("tripes.core.search_ground", lambda *a, **k: [])
    monkeypatch.setattr("tripes.core.search_vueling", fake_vueling)

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-21"},
    )
    assert res.status_code == 200
    data = res.json()
    assert ("MAD", "PMI") in pares
    assert data["flights_found"] == 2
    assert data["options"][0]["air"]["airline"] == "Vueling"
    assert data["options"][0]["total_eur"] == pytest.approx(15.0)


def test_vueling_caido_no_tumba_la_busqueda(client, monkeypatch):
    def boom(*args, **kwargs):
        raise VuelingError("vueling-cli no está instalado")

    monkeypatch.setattr("tripes.core.search_flights", lambda *a, **k: [_flight()])
    monkeypatch.setattr("tripes.core.search_ground", lambda *a, **k: [])
    monkeypatch.setattr("tripes.core.search_vueling", boom)

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Mallorca", "date": "2026-12-21"},
    )
    assert res.status_code == 200
    assert res.json()["options"][0]["air"]["airline"] == "Ryanair"


def test_vueling_no_entra_en_tren_vuelo_tren(client, monkeypatch):
    """Madrid→Málaga: Ryanair pide una sola vez los orígenes de A, B y C; Vueling solo entra en A y B."""
    ryanair, vueling = [], []

    def fake_flights(origins, dests, date):
        ryanair.append((origins, dests))
        return []

    def fake_vueling(pairs, date):
        vueling.append(pairs)
        return [], []

    monkeypatch.setattr("tripes.core.search_flights", fake_flights)
    monkeypatch.setattr("tripes.core.search_ground", lambda *a, **k: [])
    monkeypatch.setattr("tripes.core.search_vueling", fake_vueling)

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Málaga", "date": "2026-12-21"},
    )
    assert res.status_code == 200
    # una sola llamada Ryanair, y cubre el origen directo y las alternativas
    assert len(ryanair) == 1
    assert "MAD" in ryanair[0][0]
    assert "SCQ" in ryanair[0][0]
    # Vueling sigue entrando solo en A y B, nunca en la de tren→vuelo→tren
    assert len(vueling) == 2


def test_los_trenes_empienzan_sin_esperar_a_vueling(client, monkeypatch):
    """El bucle de trenes arranca con los vuelos de Ryanair; cuando Vueling
    aterriza, sus ciudades nuevas también se buscan."""
    trenes = []
    tren_en_marcha = threading.Event()

    def fake_flights(origins, dests, date):
        # ryanair: directo MAD→AGP y una salida alternativa SCQ→AGP
        return [_flight(dest="AGP"), _flight(origin="SCQ", dest="AGP", price=30.0)]

    def fake_vueling(pairs, date):
        # no termina hasta que el bucle de trenes haya pedido su primera
        # ciudad: si tripes esperara a Vueling, esto agotaría el wait y fallaría
        assert tren_en_marcha.wait(10)
        return [_vy_flight(dest="BIO")], []  # ciudad que solo vuela Vueling

    def fake_ground(from_city, to_city, date):
        trenes.append((from_city, to_city))
        if (from_city, to_city) != ("Madrid", "Málaga"):
            tren_en_marcha.set()
        return []

    monkeypatch.setattr("tripes.core.search_flights", fake_flights)
    monkeypatch.setattr("tripes.core.search_ground", fake_ground)
    monkeypatch.setattr("tripes.core.search_bus", lambda *a, **k: [])
    monkeypatch.setattr("tripes.core.search_vueling", fake_vueling)

    res = client.post(
        "/api/search",
        json={"origin": "Madrid", "destination": "Málaga", "date": "2026-12-21"},
    )
    assert res.status_code == 200
    # la tanda de SCQ corrió mientras Vueling seguía en el aire
    assert ("Madrid", "Santiago de Compostela") in trenes
    # y la ciudad que solo vuela Vueling (BIO) se buscó tras el merge
    assert ("Bilbao", "Málaga") in trenes
