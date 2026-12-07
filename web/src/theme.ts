import type { CSSProperties } from "react";

export const C = {
  navy: "#0a0f2e",
  cream: "#fff3d1",
  amber: "#ffb000",
  cyan: "#3df2ff",
  magenta: "#ff4fa3",
  green: "#5cff7a",
  red: "#ff5a4a",
  dim: "#4a5aa8",
  land: "#2a8f5a",
};

export const MODE_COLOR = { air: C.cyan, train: C.amber, bus: C.magenta } as const;

export const glow = (color: string): CSSProperties => ({
  color,
  textShadow: `0 0 10px ${color}, 2px 0 rgba(255,0,90,0.3), -2px 0 rgba(0,210,255,0.3)`,
});
