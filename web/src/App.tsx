import { useEffect, useMemo, useRef, useState } from "react";
import { fetchPlaces, searchStream } from "./api";
import { Header } from "./components/Header";
import { Results } from "./components/Results";
import { SearchForm } from "./components/SearchForm";
import { Tuning } from "./components/Tuning";
import { Typed } from "./components/Typed";
import { RouteMap } from "./components/RouteMap";
import { shortDate } from "./format";
import { project } from "./map";
import { makeLocator, suggestions } from "./places";
import { C, glow } from "./theme";
import type { Place, Query, SearchResult } from "./types";

type View =
  | { name: "home" }
  | { name: "tuning"; lines: string[] }
  | { name: "results"; result: SearchResult }
  | { name: "error"; message: string };

const inTwoWeeks = () => new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);

const RAINBOW = [C.red, C.amber, C.green, C.cyan, C.magenta];

export const App = () => {
  const [places, setPlaces] = useState<Place[]>([]);
  const [placesError, setPlacesError] = useState("");
  const [query, setQuery] = useState<Query>({ origin: "", destination: "", date: inTwoWeeks(), return_date: "" });
  const [view, setView] = useState<View>({ name: "home" });
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    fetchPlaces().then(setPlaces).catch((e: unknown) => setPlacesError(e instanceof Error ? e.message : String(e)));
  }, []);

  const locate = useMemo(() => makeLocator(places), [places]);
  const dots = useMemo(() => places.map((p) => project([p.lon, p.lat])), [places]);
  const options = useMemo(() => suggestions(places), [places]);

  const search = async (q: Query) => {
    setQuery(q);
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setView({ name: "tuning", lines: [] });
    try {
      const result = await searchStream(q, {
        signal: controller.signal,
        onLog: (line) => setView((v) => (v.name === "tuning" ? { ...v, lines: [...v.lines, line] } : v)),
      });
      setView({ name: "results", result });
    } catch (e: unknown) {
      if (controller.signal.aborted) return;
      setView({ name: "error", message: e instanceof Error ? e.message : String(e) });
    }
  };

  const home = () => {
    abort.current?.abort();
    setView({ name: "home" });
  };

  const atHome = view.name === "home";
  const route = atHome ? "TREN + BUS + AVIÓN" : `${query.origin.toUpperCase()} → ${query.destination.toUpperCase()}`;
  const date = atHome ? shortDate(new Date().toISOString()) : shortDate(query.date) + (query.return_date ? ` – ${shortDate(query.return_date)}` : "");
  const page = { home: "P100", tuning: "P101", results: "P102", error: "P404" }[view.name];

  return (
    <div className="tube">
      <div className="screen">
        <Header page={page} route={route} date={date} onHome={atHome ? undefined : home} />
        {atHome && (
          <section className="home">
            <div className="home-left">
              <h1 className="logo">
                <span style={glow(C.cream)}>trip</span>
                <span style={glow(C.amber)}>ES</span>
              </h1>
              <div className="rainbow">{RAINBOW.map((c) => <i key={c} style={{ background: c }} />)}</div>
              <Typed text="EL VUELO BARATO NO SIEMPRE LLEGA A TU CIUDAD." className="claim" style={glow(C.cream)} delay={200} />
              <Typed text="TRIPES COMBINA TREN, BUS Y AVIÓN Y TE DA LA RUTA MÁS BARATA." className="claim claim-2" style={glow(C.green)} delay={1600} />
              <SearchForm places={options} initial={query} onSearch={search} />
              {placesError && <p className="note">AVISO · {placesError}</p>}
            </div>
            <div className="home-map">
              <RouteMap locate={locate} segments={[]} runKey="home" dots={dots} />
            </div>
          </section>
        )}
        {view.name === "tuning" && <Tuning lines={view.lines} />}
        {view.name === "results" && <Results key={JSON.stringify(query)} result={view.result} locate={locate} dots={dots} />}
        {view.name === "error" && (
          <section className="empty">
            <div style={glow(C.red)} className="empty-title">SEÑAL PERDIDA</div>
            <p style={glow(C.cream)}>{view.message.toUpperCase()}</p>
            <button type="button" className="go" onClick={home}>◀ VOLVER</button>
          </section>
        )}
        <footer className="footer">
          PRECIOS REALES DE RENFE, ALSA, RYANAIR Y VUELING EN EL MOMENTO DE BUSCAR · CADA BILLETE SE COMPRA POR SEPARADO: CONFIRMA EN CADA WEB ·{" "}
          <a href="https://github.com/ahorrandocon20/tripes" target="_blank" rel="noopener noreferrer">OPEN SOURCE</a>
        </footer>
        <div className="scanlines" />
        <div className="vignette" />
      </div>
    </div>
  );
};
