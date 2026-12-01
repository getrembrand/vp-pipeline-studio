/**
 * Data for the illustrated shot previews.
 *
 * These drawings are stand-ins: the simulator produces no pixels. Each scene is a
 * list of flat shapes tagged with a role, and each render pass colours the roles
 * differently (Lumen colours, path-traced colours, depth, normals).
 */

import type { SceneKind } from "@/api/types";

export const VIEW_WIDTH = 320;
export const VIEW_HEIGHT = 180;

export type Role =
  | "sky"
  | "light"
  | "far"
  | "wall"
  | "roof"
  | "opening"
  | "ground"
  | "path"
  | "near";

export type Shape =
  | { kind: "rect"; role: Role; x: number; y: number; width: number; height: number }
  | { kind: "ellipse"; role: Role; cx: number; cy: number; rx: number; ry: number }
  | { kind: "polygon"; role: Role; points: string };

export type Palette = Record<Role, string>;

export interface Scene {
  shapes: Shape[];
  lumen: Palette;
  pathTraced: Palette;
  /** Whether openings (windows, lamps) glow in the path-traced look. */
  glow: boolean;
  /** Where the hero building meets the ground; the path-traced look adds a shadow here. */
  shadow: { x: number; width: number };
}

const HOUSE: Shape[] = [
  { kind: "rect", role: "sky", x: 0, y: 0, width: 320, height: 122 },
  { kind: "ellipse", role: "light", cx: 262, cy: 30, rx: 13, ry: 13 },
  { kind: "ellipse", role: "far", cx: 30, cy: 96, rx: 46, ry: 30 },
  { kind: "ellipse", role: "far", cx: 96, cy: 100, rx: 34, ry: 24 },
  { kind: "ellipse", role: "far", cx: 282, cy: 94, rx: 50, ry: 34 },
  { kind: "rect", role: "wall", x: 118, y: 58, width: 128, height: 64 },
  { kind: "polygon", role: "roof", points: "106,60 182,26 258,60" },
  { kind: "rect", role: "opening", x: 170, y: 86, width: 24, height: 36 },
  { kind: "rect", role: "opening", x: 132, y: 74, width: 24, height: 20 },
  { kind: "rect", role: "opening", x: 208, y: 74, width: 24, height: 20 },
  { kind: "rect", role: "ground", x: 0, y: 122, width: 320, height: 58 },
  { kind: "polygon", role: "path", points: "164,122 200,122 250,180 114,180" },
  { kind: "ellipse", role: "near", cx: 34, cy: 162, rx: 52, ry: 30 },
  { kind: "ellipse", role: "near", cx: 296, cy: 166, rx: 44, ry: 28 },
];

const GARDEN: Shape[] = [
  { kind: "rect", role: "sky", x: 0, y: 0, width: 320, height: 118 },
  { kind: "ellipse", role: "light", cx: 70, cy: 28, rx: 12, ry: 12 },
  { kind: "ellipse", role: "far", cx: 50, cy: 88, rx: 60, ry: 38 },
  { kind: "ellipse", role: "far", cx: 150, cy: 94, rx: 50, ry: 30 },
  { kind: "ellipse", role: "far", cx: 262, cy: 86, rx: 66, ry: 40 },
  { kind: "rect", role: "wall", x: 196, y: 70, width: 70, height: 48 },
  { kind: "polygon", role: "roof", points: "188,72 231,50 274,72" },
  { kind: "rect", role: "opening", x: 222, y: 90, width: 18, height: 28 },
  { kind: "rect", role: "ground", x: 0, y: 118, width: 320, height: 62 },
  { kind: "polygon", role: "path", points: "60,118 130,118 210,180 20,180" },
  { kind: "ellipse", role: "near", cx: 280, cy: 160, rx: 56, ry: 30 },
  { kind: "ellipse", role: "near", cx: 14, cy: 168, rx: 34, ry: 22 },
];

export const SCENES: Record<Exclude<SceneKind, "none">, Scene> = {
  villa_day: {
    shapes: HOUSE,
    glow: false,
    shadow: { x: 118, width: 128 },
    lumen: {
      sky: "#7fb6ee", light: "#fff6c8", far: "#2f7d3a", wall: "#e9d9bd", roof: "#b4532e",
      opening: "#7a4a2a", ground: "#59a84a", path: "#c9b594", near: "#1f6a2c",
    },
    pathTraced: {
      sky: "#a9cdee", light: "#fffbe6", far: "#5d8a55", wall: "#f1e6d2", roof: "#a8674d",
      opening: "#6b4a37", ground: "#86ab6c", path: "#d8cbb2", near: "#3f7a41",
    },
  },
  garden_day: {
    shapes: GARDEN,
    glow: false,
    shadow: { x: 196, width: 70 },
    lumen: {
      sky: "#86bdf0", light: "#fff6c8", far: "#2c8438", wall: "#d8c7a6", roof: "#8e4a2c",
      opening: "#5e3a22", ground: "#4fae47", path: "#bfae8d", near: "#1c6d2a",
    },
    pathTraced: {
      sky: "#b1d2ee", light: "#fffbe6", far: "#64935a", wall: "#e8dcc4", roof: "#93654e",
      opening: "#5f4636", ground: "#8cb272", path: "#d5c8ae", near: "#467f45",
    },
  },
  chalet_dusk: {
    shapes: HOUSE,
    glow: true,
    shadow: { x: 118, width: 128 },
    lumen: {
      sky: "#5b5fa6", light: "#ffd7a0", far: "#1d3a35", wall: "#2a2b33", roof: "#17181d",
      opening: "#3a3b45", ground: "#2f5a3a", path: "#575a5f", near: "#143326",
    },
    pathTraced: {
      sky: "#8a78a8", light: "#ffe2b8", far: "#34504a", wall: "#3b3a41", roof: "#24242a",
      opening: "#f3c06a", ground: "#4a6a4c", path: "#77777a", near: "#2a4a39",
    },
  },
  street_night: {
    shapes: HOUSE,
    glow: true,
    shadow: { x: 118, width: 128 },
    lumen: {
      sky: "#0a0c18", light: "#c9d3e6", far: "#0f2a1a", wall: "#3a2a26", roof: "#141218",
      opening: "#2a2422", ground: "#4a1f20", path: "#5a2a2a", near: "#0b2414",
    },
    pathTraced: {
      sky: "#131a2c", light: "#dfe6f2", far: "#1f3a2a", wall: "#5a4f45", roof: "#22212a",
      opening: "#f6cf83", ground: "#3d3a36", path: "#6c655c", near: "#1d3a26",
    },
  },
};

/** Distance from camera per role, 0 (far, black) to 1 (near, white). */
export const DEPTH: Record<Role, number> = {
  sky: 0, light: 0, far: 0.22, wall: 0.5, roof: 0.46, opening: 0.52, ground: 0.72, path: 0.76,
  near: 0.95,
};

/** Standard normal-map colours: blue faces the camera, green faces up. */
export const NORMALS: Record<Role, string> = {
  sky: "#05060a", light: "#05060a", far: "#8f8be0", wall: "#8080ff", roof: "#80c8c8",
  opening: "#8080ff", ground: "#80ff80", path: "#80ff80", near: "#9a94e8",
};
