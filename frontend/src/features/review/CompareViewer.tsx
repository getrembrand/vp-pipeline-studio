import clsx from "clsx";
import { type KeyboardEvent, useRef, useState } from "react";

import type { Clip, KeyframeSource } from "@/api/types";
import {
  type Pass,
  ScenePreview,
} from "@/components/ScenePreview/ScenePreview";
import { stillFor } from "@/components/ScenePreview/stills";

import styles from "./review.module.css";
import { Transport } from "./Transport";
import { usePlayback } from "./usePlayback";

interface CompareViewerProps {
  clip: Clip;
  keyframe: KeyframeSource;
  fps: number;
  /** The picture under the wipe: the original, or the result again for another version. */
  leftPass: "comp_v1" | "comp_v2";
  leftLabel: string;
  rightLabel: string;
}

/** True when both sides of the compare have a clip to play, not only a still. */
export function hasVideo(clip: Clip): boolean {
  return Boolean(clip.videos.comp_v1 && clip.videos.comp_v2);
}

/**
 * Before/after wipe: drag the handle to reveal the left picture under the right one.
 * Shots with video get a transport bar, and both sides stay on the same frame.
 */
export function CompareViewer({
  clip,
  keyframe,
  fps,
  leftPass,
  leftLabel,
  rightLabel,
}: CompareViewerProps) {
  const [split, setSplit] = useState(50); // percent of the width that shows the left picture
  const rightVideo = useRef<HTMLVideoElement>(null);
  const leftVideo = useRef<HTMLVideoElement>(null);
  const playback = usePlayback([rightVideo, leftVideo], fps, clip.frame_count);
  const video = hasVideo(clip);

  const layer = (pass: Pass, ref: typeof rightVideo) =>
    video ? (
      <video
        ref={ref}
        className={styles.layer}
        src={clip.videos[pass]}
        muted
        playsInline
        preload="auto"
        onLoadedData={() => playback.seek(playback.frame)}
      />
    ) : (
      <ScenePreview
        scene={clip.scene}
        pass={pass}
        src={stillFor(clip, pass, keyframe)}
        className={styles.layer}
      />
    );

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!video || event.target instanceof HTMLSelectElement) return;
    const actions: Record<string, () => void> = {
      " ": playback.toggle,
      ArrowLeft: () => playback.step(-1),
      ArrowRight: () => playback.step(1),
      Home: () => playback.seek(0),
      End: () => playback.seek(clip.frame_count - 1),
    };
    const action = actions[event.key];
    if (!action) return;
    event.preventDefault();
    action();
  };

  return (
    <div
      className={styles.player}
      onKeyDown={onKeyDown}
      tabIndex={video ? 0 : undefined}
    >
      <div className={clsx(styles.playerInner, video && styles.withTransport)}>
        <div className={styles.compare}>
          {layer("comp_v2", rightVideo)}
          <div
            className={styles.layerClip}
            style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
          >
            {layer(leftPass, leftVideo)}
          </div>

          <span className={styles.tagLeft}>{leftLabel}</span>
          <span className={styles.tagRight}>{rightLabel}</span>
          <div
            className={styles.handle}
            style={{ left: `${split}%` }}
            aria-hidden
          />

          <input
            className={styles.slider}
            type="range"
            min={0}
            max={100}
            value={split}
            onChange={(event) => setSplit(Number(event.target.value))}
            onKeyDown={(event) => {
              // Arrow keys step frames when there is video; the wipe is then mouse-only.
              if (video && event.key.startsWith("Arrow"))
                event.preventDefault();
            }}
            aria-label={`Wipe between ${leftLabel} and ${rightLabel}`}
          />
        </div>

        {video && (
          <Transport
            playback={playback}
            startFrame={clip.start_frame}
            frameCount={clip.frame_count}
            fps={fps}
          />
        )}
      </div>
    </div>
  );
}
