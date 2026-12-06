"""CLI de tripes: presentación — paneles rich, JSON y apertura de enlaces.

La búsqueda vive en core.build_trip; aquí solo se pintan sus resultados.
"""

from __future__ import annotations

import json
import sys
import webbrowser
from datetime import datetime

import typer
from rich.console import Console, Group
from rich.panel import Panel
from rich.style import Style
from rich.text import Text

from tripes.air import AirError
from tripes.core import build_trip
from tripes.geo import GeoError


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _fail(message: str) -> None:
    print(json.dumps({"error": {"message": message}}, ensure_ascii=False), file=sys.stderr)
    raise typer.Exit(code=1)


def _hm(iso: str) -> str:
    return iso[11:16]


def _flight_times(air: dict) -> str:
    """'HH:MM→HH:MM' con '+1' si el vuelo aterriza al día siguiente."""
    departure = datetime.fromisoformat(air["departure"])
    arrival = datetime.fromisoformat(air["arrival"])
    days = (arrival.date() - departure.date()).days
    suffix = f"+{days}" if days > 0 else ""
    return f"{departure:%H:%M}→{arrival:%H:%M}{suffix}"


def plan(
    from_city: str = typer.Argument(metavar="ORIGEN", help="Ciudad o IATA de salida"),
    to_city: str = typer.Argument(metavar="DESTINO", help="Ciudad o IATA de llegada"),
    date: str = typer.Option(
        ..., "--date", "-d", help="Fecha de llegada YYYY-MM-DD: el trayecto sale y llega ese día"
    ),
    return_date: str | None = typer.Option(
        None, "--return", "-r", help="Fecha de llegada de la vuelta YYYY-MM-DD: ida y vuelta en una ejecución"
    ),
    margin_minutes: int = typer.Option(
        150, "--margin", help="Colchón mínimo en minutos entre vuelo y tren o bus"
    ),
    via: list[str] = typer.Option(
        [], "--via", help="Ciudad/IATA candidato extra fuera del radio (repetible)"
    ),
    top: int = typer.Option(10, "--top", help="Opciones (o viajes) a mostrar"),
    links: bool = typer.Option(
        False, "--links", help="Mostrar el enlace de compra de cada tramo"
    ),
    open_rank: int | None = typer.Option(
        None, "--open", help="Nº de opción cuyos enlaces de compra se abren en el navegador"
    ),
    output_format: str = typer.Option("text", "--format", help="Salida: text o json"),
    no_cache: bool = typer.Option(False, "--no-cache", help="No leer ni escribir la caché"),
) -> None:
    if output_format not in ("text", "json"):
        _fail(f"formato desconocido {output_format!r}: usa text o json")
    try:
        payload = build_trip(
            from_city,
            to_city,
            date,
            return_date=return_date,
            margin_minutes=margin_minutes,
            via=via,
            top=top,
            no_cache=no_cache,
        )
    except ValueError as e:
        _fail(str(e))
    except GeoError as e:
        _fail(str(e))
    except AirError as e:
        _fail(f"tramo aéreo no disponible: {e}")

    if output_format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif payload["trip"] == "round_trip":
        _print_round_text(payload, links)
    else:
        _print_text(payload, links)
    _open_links(payload, open_rank)


def _urls_of(opt: dict) -> list[str]:
    """Enlaces de compra de una opción (una pata del viaje)."""
    urls = []
    if opt["ground"] and opt["ground"]["shop_url"]:
        urls.append(opt["ground"]["shop_url"])
    if opt.get("air") and opt["air"]["booking_url"]:
        urls.append(opt["air"]["booking_url"])
    if opt.get("ground2") and opt["ground2"]["shop_url"]:
        urls.append(opt["ground2"]["shop_url"])
    return urls


def _open_links(payload: dict, open_rank: int | None) -> None:
    """Abre en el navegador los enlaces de la opción N: no depende del terminal."""
    if open_rank is None:
        return
    shown = payload["options"]
    if not 1 <= open_rank <= len(shown):
        _fail(f"no hay opción {open_rank}: hay {len(shown)} en pantalla (--top)")
    chosen = shown[open_rank - 1]
    if payload["trip"] == "round_trip":
        urls = _urls_of(chosen["outbound"]) + _urls_of(chosen["return"])
    else:
        urls = _urls_of(chosen)
    if not urls:
        _log(f"la opción {open_rank} no tiene enlaces de compra")
        return
    for url in urls:
        if not webbrowser.open(url):
            _log(f"aviso: no se pudo abrir {url[:60]}…")
    _log(f"abiertos {len(urls)} enlaces de la opción {open_rank} en el navegador")


def _leg_line(text: str, price: float) -> Text:
    """Una pieza del viaje (tren, bus o vuelo) con su precio destacado."""
    line = Text(text)
    line.append(f"{price:.2f} €", "bold")
    return line


def _link_line(label: str, url: str) -> Text:
    line = Text(label, "dim")
    # Style(link=...) hace que los terminales con soporte OSC 8 (iTerm2, Warp,
    # VS Code) abran el URL completo al click; el texto entero se muestra para
    # que en el resto se pueda copiar a mano. Abrir sin click: --open N.
    line.append(url, Style(link=url, color="cyan", underline=True))
    return line


def _option_lines(opt: dict, links: bool = False) -> list[Text]:
    """Las líneas de una opción con su estilo; el llamador las mete en el Panel."""
    air = opt.get("air")
    if opt["ground"] is None and opt.get("air"):
        lines = [
            _leg_line(
                f"vuelo {air['airline']} {air['origin_iata']}→{air['dest_iata']}"
                f" {_flight_times(air)} · ",
                air["price_eur"],
            )
        ]
        lines[0].append(" · sin tren ni bus", "dim")
    elif opt["pattern"] == "ground_only":
        ground = opt["ground"]
        lines = [
            _leg_line(
                f"{_mode(ground)} {ground['from_city']}→{ground['to_city']} {ground['service']}"
                f" {_hm(ground['departure'])}→{_hm(ground['arrival'])} · ",
                ground["price_eur"],
            )
        ]
        lines[0].append(" · sin avión", "dim")
    elif opt["pattern"] == "ground_air":
        ground = opt["ground"]
        transfer = opt["transfer"]
        lines = [
            _leg_line(
                f"{_mode(ground)} {ground['from_city']}→{ground['to_city']} {ground['service']}"
                f" {_hm(ground['departure'])}→{_hm(ground['arrival'])} · ",
                ground["price_eur"],
            ),
            Text(
                f"traslado estación→aeropuerto {transfer['minutes']} min"
                f" / {transfer['cost_eur']:.2f} € · espera {opt['gap_minutes']} min",
                "dim",
            ),
            _leg_line(
                f"vuelo {air['airline']} {air['origin_iata']}→{air['dest_iata']}"
                f" {_flight_times(air)} · ",
                air["price_eur"],
            ),
        ]
    elif opt["pattern"] == "air_ground":  # primero el avión, luego el tren a casa
        ground = opt["ground"]
        transfer = opt["transfer"]
        next_day = ground["departure"][:10] > air["arrival"][:10]
        when = " (día siguiente)" if next_day else ""
        lines = [
            _leg_line(
                f"vuelo {air['airline']} {air['origin_iata']}→{air['dest_iata']}"
                f" {_flight_times(air)} · ",
                air["price_eur"],
            ),
            Text(
                f"traslado aeropuerto→estación {transfer['minutes']} min"
                f" / {transfer['cost_eur']:.2f} € · espera {opt['gap2_minutes']} min",
                "dim",
            ),
            _leg_line(
                f"{_mode(ground)} {ground['from_city']}→{ground['to_city']} {ground['service']}"
                f" {_hm(ground['departure'])}→{_hm(ground['arrival'])}{when} · ",
                ground["price_eur"],
            ),
        ]
    else:  # ground_air_ground: tren → vuelo → tren
        ground = opt["ground"]
        ground2 = opt["ground2"]
        transfer = opt["transfer"]
        transfer2 = opt["transfer2"]
        next_day = ground2["departure"][:10] > air["arrival"][:10]
        when = " (día siguiente)" if next_day else ""
        lines = [
            _leg_line(
                f"{_mode(ground)} {ground['from_city']}→{ground['to_city']} {ground['service']}"
                f" {_hm(ground['departure'])}→{_hm(ground['arrival'])} · ",
                ground["price_eur"],
            ),
            Text(
                f"traslado estación→aeropuerto {transfer['minutes']} min"
                f" / {transfer['cost_eur']:.2f} € · espera {opt['gap_minutes']} min",
                "dim",
            ),
            _leg_line(
                f"vuelo {air['airline']} {air['origin_iata']}→{air['dest_iata']}"
                f" {_flight_times(air)} · ",
                air["price_eur"],
            ),
            Text(
                f"traslado aeropuerto→estación {transfer2['minutes']} min"
                f" / {transfer2['cost_eur']:.2f} € · espera {opt['gap2_minutes']} min",
                "dim",
            ),
            _leg_line(
                f"{_mode(ground2)} {ground2['from_city']}→{ground2['to_city']} {ground2['service']}"
                f" {_hm(ground2['departure'])}→{_hm(ground2['arrival'])}{when} · ",
                ground2["price_eur"],
            ),
        ]
    if air and air["self_transfer"]:
        lines.append(Text("aviso: self-transfer (billetes separados)", "yellow"))
    if links:
        if opt["ground"]:
            lines.append(_link_line(f"comprar {_mode(opt['ground'])}: ", opt["ground"]["shop_url"]))
        if air and air["booking_url"]:
            lines.append(_link_line("comprar vuelo: ", air["booking_url"]))
        if opt.get("ground2") and opt["ground2"]["shop_url"]:
            lines.append(_link_line(f"comprar {_mode(opt['ground2'])} 2: ", opt["ground2"]["shop_url"]))
    return lines


def _mode(ground: dict) -> str:
    return "bus" if ground.get("mode") == "bus" else "tren"


def _kind(opt: dict) -> str:
    if opt["ground"] is None:
        return "sin tren ni bus"
    first = _mode(opt["ground"])
    if opt["pattern"] == "ground_only":
        return f"solo {first}"
    if opt["pattern"] == "ground_air":
        return f"{first} → vuelo"
    if opt["pattern"] == "air_ground":
        return f"vuelo → {first}"
    return f"{first} → vuelo → {_mode(opt['ground2'])}"


def _panel_title(rank: int, total: float, detail: str) -> Text:
    title = Text(f"{rank} · {total:.2f} €", "bold")
    title.append(f" · {detail}", "dim")
    return title


def _print_text(payload: dict, links: bool) -> None:
    console = Console()
    header = Text("tripes ", "bold cyan")
    header.append(f"· {payload['from']} → {payload['to']} · {payload['date']} · 1 adulto")
    console.print(header)
    console.print(
        Text(
            f"origen {', '.join(payload['origin_airports'])}"
            f" · destino {', '.join(payload['destination_airports'])}"
            f" · {len(payload['candidates'])} salidas y {len(payload['reverse_candidates'])} llegadas alternativas",
            "dim",
        )
    )
    if payload["ground_unavailable"]:
        console.print(
            Text(f"tramo terrestre fallido en: {'; '.join(payload['ground_unavailable'])}", "yellow")
        )
    if not payload["options"]:
        console.print("sin combinaciones compatibles: prueba --margin menor u otra fecha.")
        return
    for i, opt in enumerate(payload["options"], start=1):
        title = _panel_title(i, opt["total_eur"], _kind(opt))
        border = "green" if i == 1 else "none"
        console.print(
            Panel(Group(*_option_lines(opt, links)), title=title, title_align="left", border_style=border)
        )
    console.print(
        Text(
            f"se muestran {payload['count']} de {payload['total_options']} opciones"
            " · --format json incluye horarios completos y enlaces de compra",
            "dim",
        )
    )


def _print_round_text(payload: dict, links: bool) -> None:
    console = Console()
    header = Text("tripes ", "bold cyan")
    header.append(
        f"· {payload['from']} ⇄ {payload['to']} · ida {payload['departure_date']}"
        f" · vuelta {payload['return_date']} · 1 adulto"
    )
    console.print(header)
    for leg_label, leg in (("ida", payload["outbound"]), ("vuelta", payload["return"])):
        if leg["ground_unavailable"]:
            console.print(
                Text(f"{leg_label}: tramo terrestre fallido en {'; '.join(leg['ground_unavailable'])}", "yellow")
            )
        if leg["ground_empty"]:
            console.print(
                Text(f"{leg_label}: sin trenes ni buses con tarifa en {'; '.join(leg['ground_empty'])}", "dim")
            )
    if not payload["options"]:
        console.print("sin viajes posibles: alguna de las dos patas no tiene combinaciones.")
        return
    for i, trip in enumerate(payload["options"], start=1):
        block = [Text("ida", "bold dim")]
        block += _option_lines(trip["outbound"], links)
        block += [Text(""), Text("vuelta", "bold dim")]
        block += _option_lines(trip["return"], links)
        title = _panel_title(
            i,
            trip["total_eur"],
            f"ida {trip['outbound']['total_eur']:.2f} € + vuelta {trip['return']['total_eur']:.2f} €",
        )
        border = "green" if i == 1 else "none"
        console.print(Panel(Group(*block), title=title, title_align="left", border_style=border))
    console.print(
        Text(
            f"se muestran {payload['count']} viajes ordenados por total"
            " · ida y vuelta van por separado: ni misma compañía ni mismos aeropuertos"
            " · --format json incluye enlaces de compra",
            "dim",
        )
    )


def main() -> None:
    typer.run(plan)
