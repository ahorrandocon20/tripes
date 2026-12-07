import type { GroundLeg, Option, Segment } from "./types";

const MONTHS = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"];

export const euro = (n: number) => `${n.toFixed(2).replace(".", ",")} €`;

export const hm = (iso: string) => iso.slice(11, 16);

export const shortDate = (iso: string) => {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
};

export const duration = (minutes: number) => `${Math.floor(minutes / 60)}H${String(minutes % 60).padStart(2, "0")}`;

const nextDay = (dep: string, arr: string) => (arr.slice(0, 10) > dep.slice(0, 10) ? " +1" : "");

const groundSegment = (g: GroundLeg): Segment => ({
  kind: g.mode,
  from: g.from_city,
  to: g.to_city,
  label: `${g.mode === "bus" ? "BUS" : "TREN"} A ${g.to_city.toUpperCase()}`,
  price: g.price_eur,
  departure: hm(g.departure),
  arrival: hm(g.arrival) + nextDay(g.departure, g.arrival),
  detail: `${g.service} · ${duration(g.duration_minutes)}${g.changes ? ` · ${g.changes} TRANSBORDO${g.changes > 1 ? "S" : ""}` : ""}`,
  url: g.shop_url,
  shop: g.mode === "bus" ? "ALSA" : "RENFE",
});

export const segments = (option: Option): Segment[] => {
  const out: Segment[] = [];
  // en vuelo→tren el tramo `ground` va después del vuelo
  const groundFirst = option.pattern !== "air_ground";
  if (option.ground && groundFirst) out.push(groundSegment(option.ground));
  if (option.air) {
    const a = option.air;
    out.push({
      kind: "air",
      from: a.origin_iata,
      to: a.dest_iata,
      label: `AVIÓN ${a.origin_iata} → ${a.dest_iata}`,
      price: a.price_eur,
      departure: hm(a.departure),
      arrival: hm(a.arrival) + nextDay(a.departure, a.arrival),
      detail: `${a.airline} · ${duration(a.duration_minutes)}${a.stops ? ` · ${a.stops} ESCALA` : ""}${a.self_transfer ? " · BILLETES SEPARADOS" : ""}`,
      url: a.booking_url,
      shop: a.airline.toUpperCase(),
    });
  }
  if (option.ground && !groundFirst) out.push(groundSegment(option.ground));
  if (option.ground2) out.push(groundSegment(option.ground2));
  return out;
};

const MODE_NAME = { air: "AVIÓN", train: "TREN", bus: "BUS" } as const;

export const patternLabel = (option: Option) => segments(option).map((s) => MODE_NAME[s.kind]).join(" + ");

export const transfers = (option: Option) =>
  // solo tren o bus trae el traslado a null: no hay aeropuerto que enlazar
  [option.transfer, option.transfer2].flatMap((t) =>
    t && t.minutes !== null && t.cost_eur !== null ? [`TRASLADO ${t.minutes} MIN · ${euro(t.cost_eur)}`] : [],
  );
