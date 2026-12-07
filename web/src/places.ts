import { project } from "./map";
import type { Place, Point } from "./types";

export const normalize = (text: string) =>
  text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

export type Locator = (nameOrIata: string) => (Point & { name: string }) | null;

export const makeLocator = (places: Place[]): Locator => {
  const byIata = new Map(places.filter((p) => p.iata).map((p) => [p.iata as string, p]));
  const byName = new Map(places.map((p) => [normalize(p.name), p]));
  return (key) => {
    const place = byIata.get(key.toUpperCase()) ?? byName.get(normalize(key));
    if (!place) return null;
    return { ...project([place.lon, place.lat]), name: place.name };
  };
};

// nombres únicos para el autocompletado, con el IATA cuando lo hay
export const suggestions = (places: Place[]) => {
  const seen = new Set<string>();
  return places.filter((p) => !seen.has(p.name) && seen.add(p.name)).sort((a, b) => a.name.localeCompare(b.name, "es"));
};
