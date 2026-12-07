import type { LonLat, Point } from "./types";

export const MAP_W = 1160;
export const MAP_H = 720;
export const CELL = 13;

const BOX = { x: 370, y: 40, w: 760, h: 567 };
const LON = [-9.6, 4.4];
const LAT = [35.9, 43.9];

// recuadro de Canarias abajo a la izquierda, como en los mapas del tiempo
export const INSET = { x: 40, y: 470, w: 300, h: 160 };
const INSET_LON = [-18.4, -13.2];
const INSET_LAT = [27.5, 29.5];

export const project = ([lon, lat]: LonLat): Point => {
  if (lat < 30 && lon < -12) {
    return {
      x: INSET.x + ((lon - INSET_LON[0]) / (INSET_LON[1] - INSET_LON[0])) * INSET.w,
      y: INSET.y + ((INSET_LAT[1] - lat) / (INSET_LAT[1] - INSET_LAT[0])) * INSET.h,
    };
  }
  return {
    x: BOX.x + ((lon - LON[0]) / (LON[1] - LON[0])) * BOX.w,
    y: BOX.y + ((LAT[1] - lat) / (LAT[1] - LAT[0])) * BOX.h,
  };
};

const SPAIN: LonLat[] = [
  [-9.3, 43.0], [-9.0, 43.3], [-8.0, 43.75], [-7.0, 43.6], [-5.8, 43.65], [-4.5, 43.4], [-3.8, 43.5],
  [-3.0, 43.35], [-1.8, 43.35], [-0.7, 42.85], [0.7, 42.7], [1.7, 42.45], [3.2, 42.4], [3.2, 41.9],
  [2.2, 41.3], [1.0, 41.05], [0.9, 40.7], [0.2, 40.2], [-0.3, 39.5], [-0.2, 39.0], [0.2, 38.75],
  [-0.5, 38.3], [-0.7, 37.6], [-1.6, 37.3], [-2.2, 36.7], [-3.5, 36.7], [-4.4, 36.7], [-5.35, 36.1],
  [-5.6, 36.0], [-6.3, 36.5], [-6.4, 36.9], [-7.4, 37.2], [-7.5, 37.6], [-7.0, 38.2], [-7.2, 38.9],
  [-7.0, 39.1], [-7.5, 39.65], [-6.9, 39.7], [-6.8, 40.3], [-6.8, 41.0], [-6.2, 41.6], [-6.6, 41.95],
  [-8.1, 41.85], [-8.2, 42.1], [-8.9, 41.9], [-8.9, 42.5],
];

const PORTUGAL: LonLat[] = [
  [-8.9, 41.9], [-8.2, 42.1], [-8.1, 41.85], [-6.6, 41.95], [-6.2, 41.6], [-6.8, 41.0], [-6.8, 40.3],
  [-6.9, 39.7], [-7.5, 39.65], [-7.0, 39.1], [-7.2, 38.9], [-7.0, 38.2], [-7.5, 37.6], [-7.4, 37.2],
  [-8.0, 37.0], [-9.0, 37.0], [-8.8, 38.4], [-9.5, 38.8], [-9.4, 39.4], [-8.7, 40.6],
];

const BALEARES: LonLat[][] = [
  [[2.35, 39.3], [2.4, 39.85], [3.4, 39.95], [3.45, 39.3]],
  [[3.8, 39.82], [3.8, 40.08], [4.35, 40.08], [4.35, 39.82]],
  [[1.15, 38.82], [1.15, 39.12], [1.65, 39.12], [1.65, 38.82]],
];

const CANARIAS: LonLat[][] = [
  [[-18.15, 27.65], [-18.15, 27.85], [-17.9, 27.85], [-17.9, 27.65]],
  [[-17.95, 28.45], [-17.95, 28.85], [-17.7, 28.85], [-17.7, 28.45]],
  [[-17.35, 28.0], [-17.35, 28.2], [-17.1, 28.2], [-17.1, 28.0]],
  [[-16.9, 28.0], [-16.9, 28.35], [-16.1, 28.6], [-16.1, 28.3], [-16.5, 28.0]],
  [[-15.8, 27.75], [-15.8, 28.15], [-15.35, 28.15], [-15.35, 27.75]],
  [[-14.5, 28.05], [-14.0, 28.75], [-13.8, 28.75], [-13.8, 28.3], [-14.2, 28.05]],
  [[-13.9, 28.85], [-13.75, 29.25], [-13.45, 29.25], [-13.4, 28.85]],
];

const inside = (p: Point, polygon: Point[]) => {
  let hit = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const a = polygon[i];
    const b = polygon[j];
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) hit = !hit;
  }
  return hit;
};

const cells = (shapes: LonLat[][], cell = CELL) => {
  const polygons = shapes.map((shape) => shape.map(project));
  const out: Point[] = [];
  for (let y = 0; y < MAP_H; y += cell) {
    for (let x = 0; x < MAP_W; x += cell) {
      const center = { x: x + cell / 2, y: y + cell / 2 };
      if (polygons.some((polygon) => inside(center, polygon))) out.push({ x, y });
    }
  }
  return out;
};

export const SPAIN_CELLS = cells([SPAIN, ...BALEARES]);
export const PORTUGAL_CELLS = cells([PORTUGAL]);
export const CANARIAS_CELLS = cells(CANARIAS, 9);

export const quad = (a: Point, c: Point, b: Point, t: number): Point => ({
  x: (1 - t) ** 2 * a.x + 2 * (1 - t) * t * c.x + t ** 2 * b.x,
  y: (1 - t) ** 2 * a.y + 2 * (1 - t) * t * c.y + t ** 2 * b.y,
});

export const quadAngle = (a: Point, c: Point, b: Point, t: number) => {
  const dx = 2 * (1 - t) * (c.x - a.x) + 2 * t * (b.x - c.x);
  const dy = 2 * (1 - t) * (c.y - a.y) + 2 * t * (b.y - c.y);
  return (Math.atan2(dy, dx) * 180) / Math.PI;
};

// punto de control a un lado de la recta, para que las rutas se curven
export const bend = (a: Point, b: Point, amount: number): Point => {
  const mx = (a.x + b.x) / 2;
  const my = (a.y + b.y) / 2;
  return { x: mx - (b.y - a.y) * amount, y: my + (b.x - a.x) * amount };
};
