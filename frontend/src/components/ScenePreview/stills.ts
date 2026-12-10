/** Picks the real frame for a view of a shot, when the project documents contain one. */

import type { Clip, KeyframeSource } from "@/api/types";

import type { Pass } from "./ScenePreview";

/** Shots with real frames show only those; they have no drawing to fall back on. */
type Pictures = Pick<Clip, "stills"> & Partial<Pick<Clip, "keyframe_url">>;

export function hasStills(clip: Pictures): boolean {
  return Object.keys(clip.stills).length > 0 || Boolean(clip.keyframe_url);
}

export function stillFor(
  clip: Pictures,
  pass: Pass,
  keyframe: KeyframeSource,
): string | undefined {
  const stills = clip.stills;
  switch (pass) {
    case "comp_v1":
      // Shots without actors in frame only have the recording of the LED wall.
      return stills.comp_v1 ?? stills.stage;
    case "comp_v2":
      return stills.comp_v2 ?? stills[`result_${keyframe}`];
    case "keyframe":
      // A keyframe the user imported is the one the pipeline uses, so it is the one shown.
      if (keyframe === "path_traced" && clip.keyframe_url)
        return clip.keyframe_url;
      // For TraceLift, the shot's own path-traced still stands in for the model's output.
      return stills[`keyframe_${keyframe}`] ?? clip.keyframe_url ?? undefined;
    case "result":
      return stills[`result_${keyframe}`];
    default:
      return stills[pass];
  }
}

/** True when the result frame is the small tile cut from Rembrand's comparison strip. */
export function isStripTile(clip: Pick<Clip, "stills">, pass: Pass): boolean {
  return pass === "result" || (pass === "comp_v2" && !clip.stills.comp_v2);
}

/** A playable clip of a view, for shots whose folder holds video. */
export function videoFor(
  clip: Pick<Clip, "videos">,
  pass: Pass,
  keyframe: KeyframeSource,
): string | undefined {
  const videos = clip.videos;
  switch (pass) {
    case "comp_v2":
      return videos.comp_v2 ?? videos[`result_${keyframe}`];
    case "result":
      return videos[`result_${keyframe}`];
    case "keyframe":
      return undefined; // a keyframe is one still
    default:
      return videos[pass];
  }
}
