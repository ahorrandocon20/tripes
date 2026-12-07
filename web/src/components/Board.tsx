import { C } from "../theme";
import { useClock } from "../useClock";

const FLAP = "0123456789€";

type Props = { label: string; value: string; color: string; delay: number; runKey: unknown };

export const Board = ({ label, value, color, delay, runKey }: Props) => {
  const t = useClock(runKey, delay + 400 + value.length * 90);
  const tick = Math.floor(t / 60);
  return (
    <div className="board">
      <div className="board-label" style={{ color: C.cream }}>{label}</div>
      <div className="board-flaps">
        {value.split("").map((char, i) => {
          const settle = delay + 300 + i * 90;
          const shown = t < delay ? " " : t < settle ? FLAP[(tick * 7 + i * 3) % FLAP.length] : char;
          return (
            <div key={i} className={`flap${char === " " ? " flap-space" : ""}`} style={{ color: t >= settle ? color : C.cream }}>
              {shown}
            </div>
          );
        })}
      </div>
    </div>
  );
};
