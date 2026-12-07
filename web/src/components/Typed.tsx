import type { CSSProperties } from "react";
import { useClock } from "../useClock";

type Props = { text: string; delay?: number; speed?: number; style?: CSSProperties; className?: string };

export const Typed = ({ text, delay = 0, speed = 28, style, className }: Props) => {
  const t = useClock(text, delay + text.length * speed + 400);
  const count = Math.max(0, Math.floor((t - delay) / speed));
  const typing = count > 0 && count <= text.length;
  return (
    <div className={className} style={style}>
      {text.slice(0, count)}
      {typing && <span className="cursor">█</span>}
      <span className="ghost">{text.slice(count)}</span>
    </div>
  );
};
