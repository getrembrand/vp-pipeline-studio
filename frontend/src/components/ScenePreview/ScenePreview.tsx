import { useId } from "react";

import type { SceneKind } from "@/api/types";

import {
  DEPTH,
  NORMALS,
  type Palette,
  type Role,
  SCENES,
  type Scene,
  type Shape,
  VIEW_HEIGHT,
  VIEW_WIDTH,
} from "./scenes";

/** Which image of the shot to draw. */
export type Pass =
  | "comp_v1" // original comp: Lumen background + filmed foreground
  | "comp_v2" // new comp: path-traced-look background + filmed foreground
  | "plate" // the filmed foreground on green, before any background
  | "lumen"
  | "depth"
  | "normals"
  | "keyframe"
  | "result"
  | "matte";

const PATH_TRACED_PASSES: ReadonlySet<Pass> = new Set(["comp_v2", "keyframe", "result"]);
const WITH_TALENT: ReadonlySet<Pass> = new Set(["comp_v1", "comp_v2"]);

const NO_PREVIEW = {
  display: "grid",
  placeItems: "center",
  background: "#14161c",
  color: "var(--text-faint)",
  fontSize: "var(--text-sm)",
} as const;

interface ScenePreviewProps {
  scene: SceneKind;
  pass: Pass;
  /** A real frame to show instead of the drawing. */
  src?: string;
  className?: string;
}

function grey(level: number): string {
  const value = Math.round(level * 255);
  return `rgb(${value}, ${value}, ${value})`;
}

function fillFor(pass: Pass, scene: Scene, role: Role): string {
  if (pass === "depth") return grey(DEPTH[role]);
  if (pass === "normals") return NORMALS[role];
  const palette: Palette = PATH_TRACED_PASSES.has(pass) ? scene.pathTraced : scene.lumen;
  return palette[role];
}

function ShapeElement({ shape, fill }: { shape: Shape; fill: string }) {
  switch (shape.kind) {
    case "rect":
      return <rect x={shape.x} y={shape.y} width={shape.width} height={shape.height} fill={fill} />;
    case "ellipse":
      return <ellipse cx={shape.cx} cy={shape.cy} rx={shape.rx} ry={shape.ry} fill={fill} />;
    case "polygon":
      return <polygon points={shape.points} fill={fill} />;
  }
}

/** The filmed foreground: a simple figure standing on the path. */
function Talent({ fill, accent }: { fill: string; accent: string }) {
  return (
    <g>
      <circle cx="176" cy="96" r="7" fill={fill} />
      <path d="M165 108 q11 -8 22 0 l3 34 h-8 l-1 26 h-10 l-1 -26 h-8 z" fill={accent} />
    </g>
  );
}

/**
 * Extra light behaviour that only the physically correct look has: a soft contact
 * shadow, darkening where walls meet the ground, and glow from lit openings.
 */
function PathTracedLighting({ scene, ids }: { scene: Scene; ids: Record<string, string> }) {
  const { x, width } = scene.shadow;
  return (
    <g>
      <rect x={x - 8} y={118} width={width + 16} height={16} fill={`url(#${ids.contact})`} />
      <rect x={0} y={122} width={VIEW_WIDTH} height={58} fill={`url(#${ids.falloff})`} />
      {scene.glow &&
        scene.shapes
          .filter((shape) => shape.role === "opening" && shape.kind === "rect")
          .map((shape, index) =>
            shape.kind === "rect" ? (
              <ellipse
                key={index}
                cx={shape.x + shape.width / 2}
                cy={shape.y + shape.height}
                rx={shape.width * 1.6}
                ry={shape.height * 0.9}
                fill={`url(#${ids.glow})`}
              />
            ) : null,
          )}
    </g>
  );
}

export function ScenePreview({ scene: sceneKind, pass, src, className }: ScenePreviewProps) {
  const scene = sceneKind === "none" ? undefined : SCENES[sceneKind];
  const uid = useId();
  if (src) {
    return (
      <img
        className={className}
        src={src}
        alt={`Frame of the shot, ${pass.replace("_", " ")} view`}
        style={{ objectFit: "cover" }}
        draggable={false}
      />
    );
  }
  if (!scene) {
    return (
      <div className={className} role="img" aria-label="No preview for this shot" style={NO_PREVIEW}>
        No preview
      </div>
    );
  }
  const ids = { contact: `${uid}-contact`, falloff: `${uid}-falloff`, glow: `${uid}-glow` };
  const isPathTraced = PATH_TRACED_PASSES.has(pass);

  return (
    <svg
      className={className}
      viewBox={`0 0 ${VIEW_WIDTH} ${VIEW_HEIGHT}`}
      preserveAspectRatio="xMidYMid slice"
      role="img"
      aria-label={`Illustrated preview, ${pass.replace("_", " ")} pass`}
    >
      <defs>
        <linearGradient id={ids.contact} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#000" stopOpacity="0.45" />
          <stop offset="1" stopColor="#000" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={ids.falloff} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#000" stopOpacity="0.18" />
          <stop offset="1" stopColor="#fff" stopOpacity="0.08" />
        </linearGradient>
        <radialGradient id={ids.glow}>
          <stop offset="0" stopColor="#ffcf7a" stopOpacity="0.55" />
          <stop offset="1" stopColor="#ffcf7a" stopOpacity="0" />
        </radialGradient>
      </defs>

      {pass === "matte" ? (
        <>
          <rect width={VIEW_WIDTH} height={VIEW_HEIGHT} fill="#000" />
          <Talent fill="#fff" accent="#fff" />
        </>
      ) : (
        <>
          {scene.shapes.map((shape, index) => (
            <ShapeElement key={index} shape={shape} fill={fillFor(pass, scene, shape.role)} />
          ))}
          {isPathTraced && <PathTracedLighting scene={scene} ids={ids} />}
          {WITH_TALENT.has(pass) && (
            <>
              {isPathTraced && <ellipse cx="177" cy="169" rx="16" ry="3.5" fill="#000" opacity="0.35" />}
              <Talent fill="#e2b48c" accent="#d7dbe2" />
            </>
          )}
        </>
      )}
    </svg>
  );
}
