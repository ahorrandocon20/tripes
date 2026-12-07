import { useMemo, useState } from "react";
import { euro, patternLabel, segments, shortDate, transfers } from "../format";
import type { Locator } from "../places";
import { C, MODE_COLOR, glow } from "../theme";
import type { LegInfo, Option, Point, SearchResult, Segment } from "../types";
import { useClock } from "../useClock";
import { Board } from "./Board";
import { LEG_MS, RouteMap } from "./RouteMap";

type Props = { result: SearchResult; locate: Locator; dots: Point[] };

const notesOf = (info: LegInfo, tag: string) => {
  const out: string[] = [];
  if (info.flights_found === 0) out.push(`${tag}SIN VUELOS DE RYANAIR NI VUELING: SOLO TREN Y BUS.`);
  // cada fallo empieza por "Origen→Destino (fecha): …"; basta con el tramo
  const failed = info.ground_unavailable.map((f) => f.split(" (")[0]);
  if (failed.length) out.push(`${tag}SIN DATOS DE TIERRA EN ${failed.join(", ")}`);
  if (info.ground_empty.length) out.push(`${tag}SIN TRENES NI BUSES CON TARIFA: ${info.ground_empty.join("; ")}`);
  return out;
};

const Legs = ({ title, color, segs, t, offset }: { title: string; color: string; segs: Segment[]; t: number; offset: number }) => (
  <div className="legend-block">
    <div className="legend-title" style={glow(color)}>{title}</div>
    {segs.map((s, i) => {
      const at = offset + 300 + (i + 1) * LEG_MS - 150;
      if (t < at) return null;
      const blink = t - at < 260 && Math.floor((t - at) / 65) % 2 === 0;
      return (
        <div key={i} className="legend-item" style={{ opacity: blink ? 0.2 : 1 }}>
          <div style={glow(C.cream)} className="legend-label">{s.label}</div>
          <div style={glow(MODE_COLOR[s.kind])} className="legend-price">{euro(s.price)}</div>
        </div>
      );
    })}
  </div>
);

const OptionCard = ({ option, title }: { option: Option; title?: string }) => (
  <div className="option-leg">
    {title && <div className="option-subtitle" style={glow(C.cyan)}>{title} · {euro(option.total_eur)}</div>}
    {segments(option).map((s, i) => (
      <div key={i} className="seg">
        <span className="seg-mode" style={{ background: MODE_COLOR[s.kind] }}>{s.kind === "air" ? "AVIÓN" : s.kind === "bus" ? "BUS" : "TREN"}</span>
        <span className="seg-route" style={glow(C.cream)}>{s.from.toUpperCase()} → {s.to.toUpperCase()}</span>
        <span className="seg-time" style={glow(C.cyan)}>{s.departure}–{s.arrival}</span>
        <span className="seg-price" style={glow(MODE_COLOR[s.kind])}>{euro(s.price)}</span>
        <span className="seg-detail">{s.detail.toUpperCase()}</span>
        <a className="seg-buy" href={s.url} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}>
          COMPRAR EN {s.shop} ↗
        </a>
      </div>
    ))}
    {transfers(option).map((line) => (
      <div key={line} className="seg-transfer">+ {line}</div>
    ))}
  </div>
);

export const Results = ({ result, locate, dots }: Props) => {
  const [selected, setSelected] = useState(0);
  const [direction, setDirection] = useState<"outbound" | "return">("outbound");
  const runKey = `${selected}-${direction}`;
  const t = useClock(runKey);

  const round = result.trip === "round_trip";
  const dates = result.trip === "round_trip" ? [result.departure_date, result.return_date] : ["", ""];
  const picked = result.options[selected];
  const legs = useMemo(() => {
    if (!picked) return { out: [], back: [] };
    if ("outbound" in picked) return { out: segments(picked.outbound), back: segments(picked.return) };
    return { out: segments(picked), back: [] };
  }, [picked]);
  const shown = direction === "return" ? legs.back : legs.out;
  const notes = round ? [...notesOf(result.outbound, "IDA: "), ...notesOf(result.return, "VUELTA: ")] : notesOf(result, "");

  if (!picked) {
    return (
      <section className="empty">
        <div style={glow(C.red)} className="empty-title">SIN SEÑAL</div>
        <p style={glow(C.cream)}>NO HAY NINGUNA COMBINACIÓN QUE LLEGUE ESE DÍA.</p>
        {notes.map((n) => <p key={n} className="note">{n}</p>)}
      </section>
    );
  }

  const boardDelay = 300 + shown.length * LEG_MS;
  const direct = !round ? result.options.find((o) => "pattern" in o && o.pattern === "direct") : undefined;
  const saving = direct && selected === 0 && direct !== picked ? direct.total_eur - picked.total_eur : 0;

  return (
    <section className="results">
      <div className="stage">
        <div className="legend">
          <div className="legend-tag" style={{ background: selected === 0 ? C.green : C.amber }}>
            {selected === 0 ? "LA MÁS BARATA" : `OPCIÓN ${selected + 1}`}
          </div>
          {round && (
            <div className="tabs">
              {(["outbound", "return"] as const).map((d) => (
                <button key={d} type="button" className={d === direction ? "tab tab-on" : "tab"} onClick={() => setDirection(d)}>
                  {d === "outbound" ? "IDA" : "VUELTA"}
                </button>
              ))}
            </div>
          )}
          <Legs title={round ? "" : patternLabel(picked as Option)} color={C.cream} segs={shown} t={t} offset={0} />
          {saving > 0 && t > boardDelay && (
            <div className="saving">{euro(saving)} MENOS QUE SOLO AVIÓN</div>
          )}
        </div>
        <RouteMap locate={locate} segments={shown} runKey={runKey} dots={dots} />
      </div>
      <Board label="TOTAL CON tripES" value={euro(picked.total_eur)} color={selected === 0 ? C.green : C.amber} delay={boardDelay} runKey={runKey} />

      <ol className="options">
        {result.options.map((o, i) => (
          <li key={i} className={i === selected ? "option option-on" : "option"} onClick={() => { setSelected(i); setDirection("outbound"); }}>
            <div className="option-head">
              <span className="option-rank">{i + 1}</span>
              <span className="option-kind" style={glow(C.cream)}>
                {"outbound" in o ? `IDA ${patternLabel(o.outbound)} · VUELTA ${patternLabel(o.return)}` : patternLabel(o)}
              </span>
              <span className="option-total" style={glow(i === 0 ? C.green : C.amber)}>{euro(o.total_eur)}</span>
            </div>
            {"outbound" in o ? (
              <>
                <OptionCard option={o.outbound} title={`IDA · ${shortDate(dates[0])}`} />
                <OptionCard option={o.return} title={`VUELTA · ${shortDate(dates[1])}`} />
              </>
            ) : (
              <OptionCard option={o} />
            )}
          </li>
        ))}
      </ol>
      {notes.map((n) => <p key={n} className="note">AVISO · {n}</p>)}
    </section>
  );
};
