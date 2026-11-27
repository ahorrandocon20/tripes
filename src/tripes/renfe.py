"""Tramo terrestre: envuelve `renfe search` (renfe-cli) y parsea su JSON."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime

from tripes.models import GroundLeg

SEARCH_TIMEOUT_SECONDS = 120
TRAIN_LIMIT = 30

_EXIT_HINTS = {
    2: "Renfe rechazó la petición (estación o fecha no válidas)",
    3: "Renfe rechazó la sesión anónima",
    5: "Renfe bloqueó o limitó la búsqueda",
    7: "renfe-cli detectó que la API de Renfe cambió",
}


class GroundError(RuntimeError):
    """El tramo terrestre no se pudo completar para esta ciudad."""


def ensure_renfe_cli() -> None:
    if shutil.which("renfe") is None:
        raise GroundError(
            "renfe-cli no está instalado. Instálalo con: "
            "uv tool install git+https://github.com/luisgonzaleznf/renfe-cli"
        )


def search_ground(from_city: str, to_city: str, travel_date: str) -> list[GroundLeg]:
    """Trenes entre dos ciudades en una fecha; tarifa más barata por tren.

    Llama al binario `renfe` en lugar de importar sus módulos: así heredamos
    su rate limit (1 búsqueda/s por máquina), sus reintentos y su manejo de
    bloqueos sin acoplarnos a su código interno.
    """
    ensure_renfe_cli()
    cmd = [
        "renfe",
        "search",
        from_city,
        to_city,
        "-d",
        travel_date,
        "--limit",
        str(TRAIN_LIMIT),
    ]
    try:
        proc = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=SEARCH_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired as e:
        raise GroundError(
            f"renfe search {from_city}→{to_city} no respondió en {SEARCH_TIMEOUT_SECONDS}s"
        ) from e
    except OSError as e:
        raise GroundError(f"no se pudo ejecutar renfe: {e}") from e

    _raise_for_exit(proc, from_city, to_city)
    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        snippet = proc.stdout[:200]
        raise GroundError(
            f"salida no-JSON de renfe search {from_city}→{to_city}: {snippet!r}"
        ) from e

    trains = doc.get("trains") or []
    if not trains:
        notice = doc.get("notice")
        if notice:
            raise GroundError(f"{from_city}→{to_city}: {notice}")
        return []

    legs: list[GroundLeg] = []
    malformed = 0
    shop_url = (doc.get("shop") or {}).get("url", "")
    for train in trains:
        fares = train.get("fares")
        if not train.get("available", False) or not fares:
            continue
        cheapest = fares[0]
        try:
            if cheapest.get("currency") != "EUR" or cheapest["price"] is None:
                continue
            departure = datetime.fromisoformat(train["departure"])
            arrival = datetime.fromisoformat(train["arrival"])
            legs.append(
                GroundLeg(
                    from_city=from_city,
                    to_city=to_city,
                    service=train["service"],
                    departure=departure,
                    arrival=arrival,
                    duration_minutes=train["duration_minutes"],
                    changes=train["changes"],
                    price_eur=float(cheapest["price"]),
                    shop_url=shop_url,
                )
            )
        except (KeyError, ValueError, TypeError):
            malformed += 1

    if malformed == len(trains):
        raise GroundError(
            f"ningún tren de {from_city}→{to_city} se pudo interpretar ({malformed} malformados)"
        )
    return legs


def _raise_for_exit(proc: subprocess.CompletedProcess, from_city: str, to_city: str) -> None:
    """Convierte un exit code de renfe-cli en un error con mensaje accionable."""
    if proc.returncode == 0:
        return
    hint = _stderr_error(proc.stderr) or _EXIT_HINTS.get(proc.returncode, "fallo desconocido")
    raise GroundError(
        f"renfe search {from_city}→{to_city} falló (exit {proc.returncode}): {hint}"
    )


def _stderr_error(stderr: str) -> str:
    """Extrae el mensaje del JSON de error que renfe-cli escribe en stderr."""
    try:
        return (json.loads(stderr) or {}).get("error", {}).get("message", "")
    except json.JSONDecodeError:
        return ""

