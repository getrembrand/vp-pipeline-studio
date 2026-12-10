/** The images a shot can be viewed as, and when each one exists. */

import type { Clip, Job, KeyframeSource, StageKey } from "@/api/types";
import type { Pass } from "@/components/ScenePreview/ScenePreview";
import { hasStills, stillFor } from "@/components/ScenePreview/stills";

/** "auto" shows what an editor would see: the top-most clip at that timecode. */
export type ViewMode = "auto" | Pass;

export interface ViewOption {
  mode: ViewMode;
  label: string;
  caption: string;
  /** The pipeline stage that must have passed before this image exists. */
  producedBy?: StageKey;
}

export const VIEW_OPTIONS: ViewOption[] = [
  {
    mode: "auto",
    label: "Viewer",
    caption: "What the editor sees: the top-most clip.",
  },
  {
    mode: "comp_v1",
    label: "Original",
    caption: "V1: filmed foreground over the Lumen background.",
  },
  {
    mode: "lumen",
    label: "Lumen",
    caption: "Real-time background render. Fast, approximate light.",
  },
  {
    mode: "plate",
    label: "Foreground",
    caption: "The filmed foreground on green, before any background.",
  },
  {
    mode: "matte",
    label: "Matte",
    caption: "White marks the filmed foreground to keep.",
  },
  {
    mode: "keyframe",
    label: "AI Keyframe",
    caption: "One physically correct frame: the look to copy.",
    producedBy: "keyframe",
  },
  {
    mode: "result",
    label: "AI background",
    caption: "Model output: the keyframe's look on every frame.",
    producedBy: "propagate",
  },
  {
    mode: "depth",
    label: "Depth",
    caption: "G-buffer: distance from camera. White is near.",
  },
  {
    mode: "normals",
    label: "Normals",
    caption: "G-buffer: which way each surface faces.",
  },
];

export type Availability = "ready" | "not_produced" | "not_in_documents";

export function availability(
  option: ViewOption,
  clip: Clip,
  latestJob: Job | undefined,
  keyframe: KeyframeSource,
): Availability {
  const produced =
    !option.producedBy ||
    (latestJob?.stages.some(
      (stage) => stage.key === option.producedBy && stage.status === "passed",
    ) ??
      false);
  if (!produced) return "not_produced";
  // There is no drawing of a plate, so this view needs a real picture of it.
  if (option.mode === "plate" && !stillFor(clip, "plate", keyframe))
    return "not_in_documents";
  if (
    option.mode !== "auto" &&
    hasStills(clip) &&
    !stillFor(clip, option.mode, keyframe)
  ) {
    return "not_in_documents";
  }
  return "ready";
}
