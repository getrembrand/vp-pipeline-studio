import { useEffect, useState } from "react";

import type { Clip } from "@/api/types";

interface BackgroundFrameProps {
  clip: Pick<Clip, "id" | "name" | "videos">;
  /** The frame to show, counted from 0. */
  frame: number;
  /** Wait this long after the frame last changed before asking for its picture. */
  settleMs?: number;
  className?: string;
}

/** The address of a small picture of one frame of a shot's original background video. */
export function backgroundFrameUrl(
  clip: Pick<Clip, "id" | "name" | "videos">,
  frame: number,
): string {
  // The shot's own video address is in the query, so another folder's shot with the same
  // id never gets this one's picture from the browser's memory.
  const of = encodeURIComponent(clip.videos.lumen ?? clip.name);
  return `/api/timeline/clips/${clip.id}/background-frame/${frame}?of=${of}`;
}

/** One frame of a shot's original background, as a small picture. */
export function BackgroundFrame({
  clip,
  frame,
  settleMs = 0,
  className,
}: BackgroundFrameProps) {
  const [shown, setShown] = useState(frame);

  useEffect(() => {
    if (!settleMs) {
      setShown(frame);
      return;
    }
    const timer = window.setTimeout(() => setShown(frame), settleMs);
    return () => window.clearTimeout(timer);
  }, [frame, settleMs]);

  return (
    <img
      className={className}
      src={backgroundFrameUrl(clip, shown)}
      alt={`Original background of ${clip.name}, frame ${shown}`}
      draggable={false}
    />
  );
}
