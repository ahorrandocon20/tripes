"""Caché en disco de búsquedas: Ryanair, Vueling, Renfe y Alsa no agradecen peticiones repetidas."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

DEFAULT_TTL_SECONDS = 6 * 3600
# tren y bus se buscan en paralelo: leer y reescribir el fichero no puede solaparse
_LOCK = threading.Lock()


def lookup(kind: str, args: tuple, ttl: int = DEFAULT_TTL_SECONDS) -> Any | None:
    """Devuelve el valor cacheado si existe y no ha caducado; None si hay que buscar."""
    with _LOCK:
        entry = _load().get(_key(kind, args))
    if entry is None:
        return None
    if time.time() - entry.get("t", 0) > ttl:
        return None
    return entry.get("v")


def store(kind: str, args: tuple, value: Any) -> None:
    with _LOCK:
        _store(kind, args, value)


def _store(kind: str, args: tuple, value: Any) -> None:
    data = _load()
    data[_key(kind, args)] = {"t": time.time(), "v": value}
    fresh = {
        key: entry
        for key, entry in data.items()
        if time.time() - entry.get("t", 0) <= DEFAULT_TTL_SECONDS
    }
    try:
        _path().write_text(json.dumps(fresh), encoding="utf-8")
    except OSError as e:
        # Cachear es una optimización: sin disco seguimos buscando en vivo.
        print(f"aviso: no se pudo escribir la caché ({e})", file=sys.stderr)


def _key(kind: str, args: tuple) -> str:
    joined = "|".join(str(a) for a in args)
    return f"{kind}:{hashlib.sha1(joined.encode()).hexdigest()}"


def _path() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    folder = Path(base) / "tripes"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "cache.json"


def _load() -> dict:
    try:
        with _path().open(encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as e:
        print(f"aviso: caché ilegible, se empieza de cero ({e})", file=sys.stderr)
        return {}
    return data if isinstance(data, dict) else {}
