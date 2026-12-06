"""Cara web: la misma búsqueda completa del CLI (tren o bus + vuelo) en el navegador.

Delega en `core.build_trip`, así hereda sus cinco patrones de combinación,
la poda de trenes por suelo de precio y la caché de cada proveedor.
"""

from __future__ import annotations

from datetime import datetime
from importlib import resources

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from tripes.air import AirError
from tripes.core import build_trip
from tripes.geo import GeoError, load_airports, load_train_cities, resolve_place

app = FastAPI(title="tripes")

TOP_OPTIONS = 10


class SearchRequest(BaseModel):
    origin: str
    destination: str
    date: str


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    page = resources.files("tripes.web").joinpath("page.html")
    return page.read_text(encoding="utf-8")


@app.post("/api/search")
def search(req: SearchRequest) -> JSONResponse:
    try:
        datetime.strptime(req.date, "%Y-%m-%d")
    except ValueError:
        return _error("fecha inválida: se espera YYYY-MM-DD", 422)
    try:
        airports = load_airports()
        train_cities = load_train_cities()
        origin = resolve_place(req.origin, airports, train_cities)
        destination = resolve_place(req.destination, airports, train_cities)
    except GeoError as e:
        return _error(str(e), 422)
    if origin.label == destination.label:
        return _error("origen y destino son el mismo lugar", 422)
    try:
        payload = build_trip(req.origin, req.destination, req.date, top=TOP_OPTIONS)
    except ValueError as e:
        return _error(str(e), 422)
    except AirError as e:
        return _error(f"tramo aéreo no disponible: {e}", 502)
    return JSONResponse(payload)


def _error(message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)
