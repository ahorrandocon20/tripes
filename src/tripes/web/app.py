"""Cara web: la misma búsqueda completa del CLI (tren o bus + vuelo) en el navegador.

Delega en `core.build_trip`, así hereda sus cinco patrones de combinación,
la poda de trenes por suelo de precio y la caché de cada proveedor.
"""

from __future__ import annotations

import io
import json
import queue
import threading
import webbrowser
from collections.abc import Iterator
from contextlib import redirect_stderr
from datetime import datetime
from importlib import resources
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from tripes.air import AirError
from tripes.core import build_trip
from tripes.geo import GeoError, load_airports, load_train_cities, resolve_place

app = FastAPI(title="tripes")

TOP_OPTIONS = 3
ICONS = {"logo.svg", "logo-mark.svg", "apple-touch-icon.png"}
DIST = Path(str(resources.files("tripes.web").joinpath("dist")))

# build_trip escribe su progreso en sys.stderr: el stream lo captura, de una en una
_search_lock = threading.Lock()

if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


class SearchRequest(BaseModel):
    origin: str
    destination: str
    date: str
    return_date: str | None = None


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    page = DIST / "index.html"
    if not page.is_file():
        return (
            "<!doctype html><title>tripes</title><pre>tripes: falta compilar la web.\n"
            "Ejecuta: pnpm --dir web install && pnpm --dir web build</pre>"
        )
    return page.read_text(encoding="utf-8")


@app.get("/{name}", response_model=None)
def icon(name: str) -> FileResponse | JSONResponse:
    """El logo y los iconos de la pestaña, que Vite deja en la raíz del build."""
    if name not in ICONS or not (DIST / name).is_file():
        return _error("no existe", 404)
    return FileResponse(DIST / name)


@app.get("/api/places")
def places() -> JSONResponse:
    """Lugares con coordenadas: alimentan el autocompletado y el mapa."""
    try:
        airports = load_airports()
        train_cities = load_train_cities()
    except GeoError as e:
        return _error(str(e), 500)
    out = [{"name": a.city, "iata": a.iata, "lat": a.lat, "lon": a.lon} for a in airports]
    named = {a.city for a in airports}
    for a in airports:
        # los tramos de tierra usan el nombre de Renfe, que a veces no es el del aeropuerto
        if a.renfe_city and a.renfe_city not in named:
            out.append({"name": a.renfe_city, "iata": None, "lat": a.lat, "lon": a.lon})
            named.add(a.renfe_city)
    out += [{"name": c.city, "iata": None, "lat": c.lat, "lon": c.lon} for c in train_cities if c.city not in named]
    return JSONResponse(out)


@app.post("/api/search")
def search(req: SearchRequest) -> JSONResponse:
    error = _validate(req)
    if error:
        return error
    try:
        payload = build_trip(
            req.origin, req.destination, req.date, return_date=req.return_date or None, top=TOP_OPTIONS
        )
    except ValueError as e:
        return _error(str(e), 422)
    except AirError as e:
        return _error(f"tramo aéreo no disponible: {e}", 502)
    return JSONResponse(payload)


@app.post("/api/search/stream", response_model=None)
def search_stream(req: SearchRequest) -> StreamingResponse | JSONResponse:
    """Igual que /api/search, pero en eventos SSE: `log` por cada paso y `result` o `error` al final."""
    error = _validate(req)
    if error:
        return error
    events: queue.Queue[tuple[str, object] | None] = queue.Queue()

    def run() -> None:
        try:
            with _search_lock, redirect_stderr(_LogSink(events)):
                payload = build_trip(
                    req.origin, req.destination, req.date,
                    return_date=req.return_date or None, top=TOP_OPTIONS,
                )
            events.put(("result", payload))
        except ValueError as e:
            events.put(("error", {"error": str(e)}))
        except AirError as e:
            events.put(("error", {"error": f"tramo aéreo no disponible: {e}"}))
        except Exception as e:  # noqa: BLE001 — el stream ya respondió 200: el fallo viaja como evento
            events.put(("error", {"error": f"fallo inesperado: {e}"}))
        finally:
            events.put(None)

    threading.Thread(target=run, daemon=True).start()

    def stream() -> Iterator[str]:
        while (event := events.get()) is not None:
            name, data = event
            yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


class _LogSink(io.TextIOBase):
    """Convierte cada línea que build_trip escribe en stderr en un evento `log`."""

    def __init__(self, events: queue.Queue) -> None:
        self._events = events
        self._buffer = ""

    def write(self, text: str) -> int:
        self._buffer += text
        *lines, self._buffer = self._buffer.split("\n")
        for line in lines:
            if line.strip():
                self._events.put(("log", {"line": line.strip()}))
        return len(text)


def _validate(req: SearchRequest) -> JSONResponse | None:
    for value in (req.date, req.return_date):
        if not value:
            continue
        try:
            datetime.strptime(value, "%Y-%m-%d")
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
    return None


def _error(message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def main() -> None:
    """`tripes-web`: arranca el servidor local y abre la web en el navegador."""
    url = "http://127.0.0.1:8000"
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=8000)
