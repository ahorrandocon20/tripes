"""Modelos de datos: tramos terrestres, tramos aéreos y opciones combinadas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class GroundLeg:
    """Un tren Renfe o un bus Alsa entre dos ciudades, con su tarifa más barata."""

    from_city: str
    to_city: str
    service: str
    departure: datetime
    arrival: datetime
    duration_minutes: int
    changes: int
    price_eur: float
    shop_url: str
    mode: str = "train"  # "train" | "bus"

    def to_dict(self) -> dict:
        return {
            "from_city": self.from_city,
            "to_city": self.to_city,
            "service": self.service,
            "departure": self.departure.isoformat(),
            "arrival": self.arrival.isoformat(),
            "duration_minutes": self.duration_minutes,
            "changes": self.changes,
            "price_eur": self.price_eur,
            "shop_url": self.shop_url,
            "mode": self.mode,
        }

    @classmethod
    def from_dict(cls, data: dict) -> GroundLeg:
        return cls(
            from_city=data["from_city"],
            to_city=data["to_city"],
            service=data["service"],
            departure=datetime.fromisoformat(data["departure"]),
            arrival=datetime.fromisoformat(data["arrival"]),
            duration_minutes=data["duration_minutes"],
            changes=data["changes"],
            price_eur=data["price_eur"],
            shop_url=data["shop_url"],
            # la caché de antes de Alsa solo tenía trenes
            mode=data.get("mode", "train"),
        )


@dataclass(frozen=True)
class AirLeg:
    """Un vuelo entre dos aeropuertos, con precio y enlace de compra."""

    origin_iata: str
    dest_iata: str
    airline: str
    departure: datetime
    arrival: datetime
    duration_minutes: int
    stops: int
    price_eur: float
    currency: str
    booking_url: str
    self_transfer: bool

    def to_dict(self) -> dict:
        return {
            "origin_iata": self.origin_iata,
            "dest_iata": self.dest_iata,
            "airline": self.airline,
            "departure": self.departure.isoformat(),
            "arrival": self.arrival.isoformat(),
            "duration_minutes": self.duration_minutes,
            "stops": self.stops,
            "price_eur": self.price_eur,
            "currency": self.currency,
            "booking_url": self.booking_url,
            "self_transfer": self.self_transfer,
        }

    @classmethod
    def from_dict(cls, data: dict) -> AirLeg:
        return cls(
            origin_iata=data["origin_iata"],
            dest_iata=data["dest_iata"],
            airline=data["airline"],
            departure=datetime.fromisoformat(data["departure"]),
            arrival=datetime.fromisoformat(data["arrival"]),
            duration_minutes=data["duration_minutes"],
            stops=data["stops"],
            price_eur=data["price_eur"],
            currency=data["currency"],
            booking_url=data["booking_url"],
            self_transfer=data["self_transfer"],
        )


@dataclass(frozen=True)
class Option:
    """Una forma de llegar: directo, tren, tren+vuelo, vuelo+tren o tren+vuelo+tren."""

    total_eur: float
    pattern: str  # "direct" | "ground_only" | "ground_air" | "air_ground" | "ground_air_ground"
    ground: GroundLeg | None
    transfer_minutes: int | None
    transfer_cost_eur: float | None
    air: AirLeg | None = None
    ground2: GroundLeg | None = None
    transfer2_minutes: int | None = None
    transfer2_cost_eur: float | None = None
    gap_minutes: int | None = None  # espera entre el primer tren y el vuelo
    gap2_minutes: int | None = None  # espera entre el vuelo y el último tren

    def to_dict(self) -> dict:
        return {
            "pattern": self.pattern,
            "total_eur": round(self.total_eur, 2),
            "ground": self.ground.to_dict() if self.ground else None,
            "transfer": None
            if self.ground is None
            else {"minutes": self.transfer_minutes, "cost_eur": self.transfer_cost_eur},
            "gap_minutes": self.gap_minutes,
            "air": self.air.to_dict() if self.air else None,
            "ground2": self.ground2.to_dict() if self.ground2 else None,
            "transfer2": None
            if self.ground2 is None
            else {"minutes": self.transfer2_minutes, "cost_eur": self.transfer2_cost_eur},
            "gap2_minutes": self.gap2_minutes,
        }
