import { useEffect, useState } from "react";

// milisegundos desde que cambió `key`: reloj común de todas las animaciones
export const useClock = (key: unknown, until = Infinity) => {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const start = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const ms = now - start;
      setElapsed(ms);
      if (ms < until) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [key, until]);
  return elapsed;
};

export const ramp = (t: number, from: number, to: number) => Math.min(1, Math.max(0, (t - from) / (to - from)));

export const smooth = (t: number, from: number, to: number) => {
  const x = ramp(t, from, to);
  return x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2;
};
