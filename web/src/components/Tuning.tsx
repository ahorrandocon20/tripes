import { useEffect, useRef } from "react";
import { C, glow } from "../theme";
import { useClock } from "../useClock";

const colorOf = (line: string) => {
  if (/vuel|vueling|ryanair/i.test(line)) return C.cyan;
  if (/\bbus(es)?\b/i.test(line)) return C.magenta;
  if (/sin |aviso|fall/i.test(line)) return C.red;
  if (/tren/i.test(line)) return C.amber;
  return C.cream;
};

const Static = () => {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    let frame = 0;
    const draw = () => {
      const img = ctx.createImageData(canvas.width, canvas.height);
      for (let i = 0; i < img.data.length; i += 4) {
        const v = Math.random() * 255;
        img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
        img.data[i + 3] = 255;
      }
      ctx.putImageData(img, 0, 0);
      frame = requestAnimationFrame(draw);
    };
    draw();
    return () => cancelAnimationFrame(frame);
  }, []);
  return <canvas ref={ref} className="static" width={160} height={90} />;
};

export const Tuning = ({ lines }: { lines: string[] }) => {
  const t = useClock("tuning");
  const seconds = Math.floor(t / 1000);
  const clock = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  const bars = 24;
  const lit = Math.floor(t / 120) % (bars + 6);
  return (
    <section className="tuning">
      {t < 650 && <Static />}
      <div className="tuning-head">
        <span style={glow(C.amber)} className="tuning-title">SINTONIZANDO{".".repeat(1 + (Math.floor(t / 400) % 3))}</span>
        <span style={glow(C.cream)} className="tuning-clock">{clock}</span>
      </div>
      <div className="tuning-bar">
        {Array.from({ length: bars }, (_, i) => (
          <i key={i} style={{ background: i < lit && i > lit - 7 ? C.green : undefined }} />
        ))}
      </div>
      <ol className="tuning-log">
        {lines.slice(-14).map((line, i, shown) => (
          <li key={lines.length - shown.length + i} style={glow(colorOf(line))}>
            <span className="tuning-prompt">&gt;</span> {line.toUpperCase()}
          </li>
        ))}
        <li style={glow(C.cream)}><span className="tuning-prompt">&gt;</span> <span className="cursor">█</span></li>
      </ol>
      <p className="tuning-hint">RENFE ADMITE UNA CONSULTA POR SEGUNDO: UNA BÚSQUEDA EN FRÍO TARDA 10–45 S. REPETIRLA ES INSTANTÁNEO GRACIAS A LA CACHÉ.</p>
    </section>
  );
};
