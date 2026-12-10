import clsx from "clsx";
import type { CSSProperties } from "react";

import type { ClipStatus, Timeline } from "@/api/types";
import { Panel } from "@/components/ui";
import { CLIP_STATUS } from "@/lib/status";
import { framesToTimecode } from "@/lib/timecode";

import { KeyframeTrack } from "./KeyframeTrack";
import styles from "./timeline.module.css";

const RULER_STEP_SECONDS = 5;
const LEGEND: ClipStatus[] = [
  "marked",
  "queued",
  "processing",
  "in_review",
  "approved",
  "rejected",
];

interface TimelineTracksProps {
  timeline: Timeline;
  selectedClipId: string | undefined;
  onSelect: (clipId: string) => void;
}

/** Horizontal placement of a clip as a share of the whole timeline. */
function placement(
  startFrame: number,
  frameCount: number,
  origin: number,
  total: number,
) {
  return {
    left: `${((startFrame - origin) / total) * 100}%`,
    width: `${(frameCount / total) * 100}%`,
  };
}

export function TimelineTracks({
  timeline,
  selectedClipId,
  onSelect,
}: TimelineTracksProps) {
  const { clips, results, fps } = timeline;
  const origin = clips[0]?.start_frame ?? 0;
  const last = clips[clips.length - 1];
  const total = last ? last.start_frame + last.frame_count - origin : 1;

  const tickFrames = RULER_STEP_SECONDS * fps;
  const ticks = Array.from(
    { length: Math.floor(total / tickFrames) + 1 },
    (_, i) => i * tickFrames,
  );
  const statusOf = (clipId: string) =>
    clips.find((clip) => clip.id === clipId)?.status;

  return (
    <Panel
      title="Timeline"
      flush
      actions={
        <ul className={styles.legend}>
          {LEGEND.map((status) => (
            <li
              key={status}
              style={{ "--tone": CLIP_STATUS[status].color } as CSSProperties}
            >
              {CLIP_STATUS[status].label}
            </li>
          ))}
        </ul>
      }
    >
      <div className={styles.tracks}>
        <div className={styles.trackLabel} />
        <div className={styles.ruler}>
          {ticks.map((offset) => (
            <span
              key={offset}
              className={clsx(styles.tick, "mono")}
              style={{ left: `${(offset / total) * 100}%` }}
            >
              {framesToTimecode(origin + offset, fps)}
            </span>
          ))}
        </div>

        <div className={styles.trackLabel}>
          <strong>KF</strong> Keyframe
        </div>
        <KeyframeTrack
          clips={clips}
          fps={fps}
          selectedClipId={selectedClipId}
          onSelect={onSelect}
          place={(clip) =>
            placement(clip.start_frame, clip.frame_count, origin, total)
          }
        />

        <div className={styles.trackLabel}>
          <strong>V2</strong> Results
        </div>
        <div className={styles.track}>
          {results.map((result) => {
            const status = statusOf(result.clip_id) ?? "in_review";
            return (
              <button
                key={result.job_id}
                className={clsx(styles.clip, styles.result)}
                style={
                  {
                    ...placement(
                      result.start_frame,
                      result.frame_count,
                      origin,
                      total,
                    ),
                    "--tone": CLIP_STATUS[status].color,
                  } as CSSProperties
                }
                onClick={() => onSelect(result.clip_id)}
                title={result.path}
              >
                <span className={styles.clipLabel}>
                  AI v{String(result.version).padStart(2, "0")}
                </span>
              </button>
            );
          })}
        </div>

        <div className={styles.trackLabel}>
          <strong>V1</strong> Edit
        </div>
        <div className={styles.track}>
          {clips.map((clip) => (
            <button
              key={clip.id}
              className={clsx(
                styles.clip,
                clip.id === selectedClipId && styles.clipSelected,
              )}
              style={
                {
                  ...placement(
                    clip.start_frame,
                    clip.frame_count,
                    origin,
                    total,
                  ),
                  "--tone": CLIP_STATUS[clip.status].color,
                } as CSSProperties
              }
              onClick={() => onSelect(clip.id)}
              aria-pressed={clip.id === selectedClipId}
              title={`${clip.name}: ${CLIP_STATUS[clip.status].label}`}
            >
              <span className={clsx(styles.clipLabel, "mono")}>
                {clip.name}
              </span>
              <span className={styles.clipSet}>{clip.set_name}</span>
            </button>
          ))}
        </div>
      </div>
    </Panel>
  );
}
