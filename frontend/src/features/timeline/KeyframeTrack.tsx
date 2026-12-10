import clsx from "clsx";
import {
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
  useState,
} from "react";
import { createPortal } from "react-dom";

import { useChooseKeyframeFrame } from "@/api/queries";
import type { Clip } from "@/api/types";
import { BackgroundFrame } from "@/components/BackgroundFrame";
import { framesToTimecode } from "@/lib/timecode";

import styles from "./timeline.module.css";

interface KeyframeTrackProps {
  clips: Clip[];
  fps: number;
  selectedClipId: string | undefined;
  onSelect: (clipId: string) => void;
  /** Where a clip sits along the timeline, as CSS `left` and `width`. */
  place: (clip: Clip) => CSSProperties;
}

interface Drag {
  clipId: string;
  frame: number;
  /** Where the preview is drawn, in window pixels. */
  x: number;
  top: number;
}

/** A shot whose job is under way cannot be changed. */
const locked = (clip: Clip) =>
  clip.status === "queued" || clip.status === "processing";

const frameAt = (event: PointerEvent<HTMLDivElement>, clip: Clip) => {
  const box = event.currentTarget.getBoundingClientRect();
  const share = (event.clientX - box.left) / Math.max(box.width, 1);
  return Math.min(
    clip.frame_count - 1,
    Math.max(0, Math.floor(share * clip.frame_count)),
  );
};

/**
 * The keyframe row of the timeline. Each shot has a marker on the frame its keyframe is
 * made from. Drag along a shot, or click, to choose another frame; the original
 * background at that frame is shown while you drag. The arrow keys move the marker by one
 * frame, and by ten with Shift.
 */
export function KeyframeTrack({
  clips,
  fps,
  selectedClipId,
  onSelect,
  place,
}: KeyframeTrackProps) {
  const choose = useChooseKeyframeFrame();
  const [drag, setDrag] = useState<Drag>();

  const commit = (clip: Clip, frame: number) => {
    if (frame === clip.generation_frame) {
      setDrag(undefined);
      return;
    }
    choose.mutate(
      { clipId: clip.id, frameIndex: frame },
      { onSettled: () => setDrag(undefined) },
    );
  };

  const follow = (event: PointerEvent<HTMLDivElement>, clip: Clip) => {
    const box = event.currentTarget.getBoundingClientRect();
    setDrag({
      clipId: clip.id,
      frame: frameAt(event, clip),
      x: Math.min(Math.max(event.clientX, 140), window.innerWidth - 140),
      top: box.top,
    });
  };

  const nudge = (event: KeyboardEvent<HTMLButtonElement>, clip: Clip) => {
    const step =
      event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step || locked(clip)) return;
    event.preventDefault();
    const frame = clip.generation_frame + step * (event.shiftKey ? 10 : 1);
    commit(clip, Math.min(clip.frame_count - 1, Math.max(0, frame)));
  };

  const dragged = drag && clips.find((clip) => clip.id === drag.clipId);

  return (
    <div className={clsx(styles.track, styles.keyframeTrack)}>
      {clips.map((clip) => {
        const frame =
          drag?.clipId === clip.id ? drag.frame : clip.generation_frame;
        const fixed = locked(clip);
        const where = `frame ${frame} (0 to ${clip.frame_count - 1})`;
        return (
          <div
            key={clip.id}
            className={clsx(
              styles.keyframeLane,
              fixed && styles.keyframeLaneLocked,
              clip.id === selectedClipId && styles.keyframeLaneSelected,
            )}
            style={place(clip)}
            title={
              fixed
                ? `${clip.name}: keyframe from ${where}. It cannot be moved while the shot is being processed.`
                : `${clip.name}: keyframe from ${where}. Drag or click to choose another frame.`
            }
            onPointerDown={(event) => {
              onSelect(clip.id);
              if (fixed || event.button !== 0) return;
              event.currentTarget.setPointerCapture(event.pointerId);
              follow(event, clip);
            }}
            onPointerMove={(event) => {
              if (drag?.clipId === clip.id && event.buttons === 1)
                follow(event, clip);
            }}
            onPointerUp={() => {
              if (drag?.clipId === clip.id) commit(clip, drag.frame);
            }}
            onPointerCancel={() => setDrag(undefined)}
          >
            <button
              type="button"
              className={styles.keyframeMarker}
              style={{
                left: `${((frame + 0.5) / Math.max(clip.frame_count, 1)) * 100}%`,
              }}
              aria-label={`Keyframe of ${clip.name}: ${where}. Use the arrow keys to move it.`}
              disabled={fixed}
              onKeyDown={(event) => nudge(event, clip)}
            />
            <span
              className={clsx(styles.keyframeNumber, "mono")}
              style={{
                left: `${((frame + 0.5) / Math.max(clip.frame_count, 1)) * 100}%`,
              }}
            >
              {frame}
            </span>
          </div>
        );
      })}

      {drag &&
        dragged &&
        // Drawn on the page itself, so it sits above the pointer however the app around
        // it is scaled or scrolled.
        createPortal(
          <div
            className={styles.keyframePreview}
            style={{ left: drag.x, top: drag.top }}
          >
            <BackgroundFrame clip={dragged} frame={drag.frame} settleMs={90} />
            <span className="mono">
              Frame {drag.frame} (0 to {dragged.frame_count - 1}) ·{" "}
              {framesToTimecode(dragged.start_frame + drag.frame, fps)}
            </span>
          </div>,
          document.body,
        )}
    </div>
  );
}
