/** Display names for the training-data vocabulary. */

import type { Atmosphere, CloudCover, FootageSource } from "@/api/types";

export const CLOUD_COVER: Record<CloudCover, string> = {
  clear: "Clear",
  partly_cloudy: "Partly cloudy",
  overcast: "Overcast",
};

export const ATMOSPHERE: Record<Atmosphere, string> = {
  clear: "Clear",
  hazy: "Hazy",
};

/** Source names as written in Whisper's document. */
export const FOOTAGE_SOURCE: Record<FootageSource, string> = {
  ftv: "FTV",
  mbi: "MBI",
  test_shoot: "Test shoot",
};

export const MAX_RATIO_STOPS = 6;

export const formatStops = (stops: number | null): string =>
  stops == null ? "Not set" : `${stops.toFixed(1)} stops`;

/** Split a luminance into skylight and directional light for a ratio given in stops. */
export function splitLuminance(luminance: number, ratioStops: number) {
  const skylight = luminance / (1 + 2 ** ratioStops);
  return { skylight, directional: luminance - skylight };
}
