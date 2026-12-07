import { CANARIAS_CELLS, CELL, INSET, MAP_H, MAP_W, PORTUGAL_CELLS, SPAIN_CELLS, bend, quad, quadAngle } from "../map";
import type { Locator } from "../places";
import { C, MODE_COLOR } from "../theme";
import type { Point, Segment } from "../types";
import { smooth, useClock } from "../useClock";

export const LEG_MS = 1300;

const PLANE = "M20,0 L8,-3 L-2,-18 L-7,-18 L-2,-3 L-14,-2 L-18,-9 L-21,-9 L-19,0 L-21,9 L-18,9 L-14,2 L-2,3 L-7,18 L-2,18 L8,3 Z";

type Route = { from: Point; to: Point; ctrl: Point; progress: number; color: string };

const Flight = ({ from, to, ctrl, progress, color }: Route) => {
  const steps = 46;
  const at = quad(from, ctrl, to, progress);
  return (
    <g>
      {Array.from({ length: steps + 1 }, (_, i) => i / steps)
        .filter((t) => t <= progress)
        .map((t) => {
          const p = quad(from, ctrl, to, t);
          return <rect key={t} x={p.x - 4} y={p.y - 4} width={8} height={8} fill={color} />;
        })}
      {progress > 0 && progress < 1 && (
        <g transform={`translate(${at.x} ${at.y}) rotate(${quadAngle(from, ctrl, to, progress)}) scale(1.6)`}>
          <path d={PLANE} fill={C.cream} stroke={C.navy} strokeWidth={1.5} />
        </g>
      )}
    </g>
  );
};

const Ground = ({ from, to, ctrl, progress, color, bus }: Route & { bus: boolean }) => {
  const d = `M${from.x},${from.y} Q${ctrl.x},${ctrl.y} ${to.x},${to.y}`;
  const at = quad(from, ctrl, to, progress);
  const ticks = (steps: number) => Array.from({ length: steps + 1 }, (_, i) => i / steps).filter((t) => t <= progress);
  return (
    <g>
      {bus ? (
        ticks(22).map((t) => {
          const p = quad(from, ctrl, to, t);
          return <rect key={t} x={p.x - 6} y={p.y - 6} width={12} height={12} rx={3} fill={color} />;
        })
      ) : (
        <>
          {ticks(26).map((t) => {
            const p = quad(from, ctrl, to, t);
            return (
              <rect key={t} x={-3} y={-12} width={6} height={24} fill={color} opacity={0.75}
                transform={`translate(${p.x} ${p.y}) rotate(${quadAngle(from, ctrl, to, t)})`} />
            );
          })}
          <path d={d} pathLength={1} strokeDasharray={`${progress} 1`} stroke={color} strokeWidth={14} fill="none" />
          <path d={d} pathLength={1} strokeDasharray={`${progress} 1`} stroke={C.navy} strokeWidth={7} fill="none" />
        </>
      )}
      {progress > 0 && progress < 1 && (
        <g transform={`translate(${at.x} ${at.y}) rotate(${quadAngle(from, ctrl, to, progress)})`}>
          <rect x={-30} y={-12} width={52} height={24} rx={bus ? 8 : 5} fill={C.cream} stroke={C.navy} strokeWidth={3} />
          <rect x={-21} y={-5} width={30} height={10} fill={color} />
        </g>
      )}
    </g>
  );
};

const City = ({ at, name, t, anchor, below }: { at: Point; name: string; t: number; anchor: "start" | "end"; below: boolean }) => {
  const pulse = 8 + 3 * Math.sin(t / 160);
  return (
    <g>
      <rect x={at.x - pulse} y={at.y - pulse} width={pulse * 2} height={pulse * 2} fill="none" stroke={C.cream} strokeWidth={3} />
      <rect x={at.x - 5} y={at.y - 5} width={10} height={10} fill={C.cream} />
      <text x={at.x + (anchor === "start" ? 18 : -18)} y={below ? at.y + 38 : at.y - 14} textAnchor={anchor} className="map-label"
        fill={C.cream} stroke={C.navy} strokeWidth={8} paintOrder="stroke">
        {name.toUpperCase()}
      </text>
    </g>
  );
};

type Props = { locate: Locator; segments: Segment[]; runKey: unknown; dots: Point[] };

export const RouteMap = ({ locate, segments, runKey, dots }: Props) => {
  const t = useClock(runKey);
  const legs = segments
    .map((s) => ({ s, from: locate(s.from), to: locate(s.to) }))
    .filter((l): l is { s: Segment; from: NonNullable<typeof l.from>; to: NonNullable<typeof l.to> } => !!l.from && !!l.to);
  const stops = legs
    .flatMap((l) => [l.from, l.to])
    .filter((p, i, all) => all.findIndex((q) => Math.hypot(q.x - p.x, q.y - p.y) < 8) === i);
  const centerX = stops.length ? stops.reduce((sum, p) => sum + p.x, 0) / stops.length : MAP_W / 2;
  return (
    <svg className="map" viewBox={`0 0 ${MAP_W} ${MAP_H}`} preserveAspectRatio="xMidYMid meet">
      {PORTUGAL_CELLS.map((c) => (
        <rect key={`p${c.x}-${c.y}`} x={c.x} y={c.y} width={CELL - 2} height={CELL - 2} fill={C.dim} opacity={0.35} />
      ))}
      {SPAIN_CELLS.map((c) => (
        <rect key={`s${c.x}-${c.y}`} x={c.x} y={c.y} width={CELL - 2} height={CELL - 2} fill={C.land} opacity={0.75} />
      ))}
      <rect x={INSET.x} y={INSET.y} width={INSET.w} height={INSET.h} fill="none" stroke={C.dim} strokeWidth={3} strokeDasharray="10 8" />
      {CANARIAS_CELLS.map((c) => (
        <rect key={`c${c.x}-${c.y}`} x={c.x} y={c.y} width={7} height={7} fill={C.land} opacity={0.75} />
      ))}
      {dots.map((d) => (
        <rect key={`d${d.x}-${d.y}`} x={d.x - 3} y={d.y - 3} width={6} height={6} fill={C.cream}
          opacity={0.25 + 0.2 * Math.sin(t / 400 + d.x)} />
      ))}
      {legs.map(({ s, from, to }, i) => {
        const progress = smooth(t, 300 + i * LEG_MS, 300 + (i + 1) * LEG_MS - 150);
        const route = { from, to, progress, color: MODE_COLOR[s.kind] };
        return s.kind === "air"
          ? <Flight key={i} {...route} ctrl={bend(from, to, 0.28)} />
          : <Ground key={i} {...route} ctrl={bend(from, to, 0.12)} bus={s.kind === "bus"} />;
      })}
      {stops.map((p, i) => (
        <City key={`${p.name}-${i}`} at={p} name={p.name} t={t + i * 300}
          anchor={p.x > centerX + 120 || p.x > MAP_W - 220 ? "end" : "start"}
          below={stops.slice(0, i).some((q) => Math.abs(q.x - p.x) < 140 && q.y - p.y > -40 && q.y - p.y < 40)} />
      ))}
    </svg>
  );
};
