export type Point = { x: number; y: number };

export type LonLat = [number, number];

export type Place = { name: string; iata: string | null; lat: number; lon: number };

export type GroundLeg = {
  from_city: string;
  to_city: string;
  service: string;
  departure: string;
  arrival: string;
  duration_minutes: number;
  changes: number;
  price_eur: number;
  shop_url: string;
  mode: "train" | "bus";
};

export type AirLeg = {
  origin_iata: string;
  dest_iata: string;
  airline: string;
  departure: string;
  arrival: string;
  duration_minutes: number;
  stops: number;
  price_eur: number;
  booking_url: string;
  self_transfer: boolean;
};

export type Transfer = { minutes: number | null; cost_eur: number | null } | null;

export type Pattern = "direct" | "ground_only" | "ground_air" | "air_ground" | "ground_air_ground";

export type Option = {
  pattern: Pattern;
  total_eur: number;
  ground: GroundLeg | null;
  transfer: Transfer;
  gap_minutes: number | null;
  air: AirLeg | null;
  ground2: GroundLeg | null;
  transfer2: Transfer;
  gap2_minutes: number | null;
};

export type LegInfo = {
  ground_unavailable: string[];
  ground_empty: string[];
  flights_found: number;
};

export type OneWay = LegInfo & {
  trip: "one_way";
  from: string;
  to: string;
  date: string;
  total_options: number;
  count: number;
  options: Option[];
};

export type RoundTripOption = { total_eur: number; outbound: Option; return: Option };

export type RoundTrip = {
  trip: "round_trip";
  from: string;
  to: string;
  departure_date: string;
  return_date: string;
  outbound: LegInfo;
  return: LegInfo;
  count: number;
  options: RoundTripOption[];
};

export type SearchResult = OneWay | RoundTrip;

export type Query = { origin: string; destination: string; date: string; return_date: string };

export type Segment = {
  kind: "air" | "train" | "bus";
  from: string;
  to: string;
  label: string;
  price: number;
  departure: string;
  arrival: string;
  detail: string;
  url: string;
  shop: string;
};
