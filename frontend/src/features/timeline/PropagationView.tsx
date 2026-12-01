import { useEffect, useRef } from "react";

import type { Clip, StageRun } from "@/api/types";

import styles from "./propagation.module.css";

interface PropagationViewProps {
  clip: Clip;
  fps: number;
  /** The running "propagate" stage: its progress says how many frames are done. */
  stage: StageRun;
  /** The model's output as a clip the browser can play. */
  outputSrc: string;
  /** What is shown until the first frame arrives. */
  inputStill: string | undefined;
  keyframeSrc: string | undefined;
  /** The other pictures the model is given: depth and normals. */
  depthSrc: string | undefined;
  normalsSrc: string | undefined;
}

const pad = (value: number, width: number) =>
  String(value).padStart(width, "0");

/**
 * The shot while the model works: each frame is shown as it is reported done, with the
 * frame count, speed and time left. The run is simulated; the frames are real files.
 */
export function PropagationView({
  clip,
  fps,
  stage,
  outputSrc,
  inputStill,
  keyframeSrc,
  depthSrc,
  normalsSrc,
}: PropagationViewProps) {
  const video = useRef<HTMLVideoElement>(null);
  const total = clip.frame_count;
  const done = Math.min(total, Math.round(stage.progress * total));

  // Show the newest finished frame. Half a frame in, so rounding never lands on a neighbour.
  useEffect(() => {
    const element = video.current;
    if (element && done > 0) element.currentTime = (done - 0.5) / fps;
  }, [done, fps]);

  const elapsed = stage.started_at
    ? (Date.now() - Date.parse(stage.started_at)) / 1000
    : 0;
  const rate = elapsed > 0.5 && done > 0 ? done / elapsed : undefined;
  const secondsLeft = rate ? Math.ceil((total - done) / rate) : undefined;
  const width = String(total).length;
  const keyframeAt = ((clip.keyframe_frame + 0.5) / total) * 100;

  return (
    <div className={styles.view}>
      {inputStill && <img className={styles.input} src={inputStill} alt="" />}
      <video
        ref={video}
        className={styles.output}
        style={{ opacity: done > 0 ? 1 : 0 }}
        src={outputSrc}
        muted
        playsInline
        preload="auto"
        onLoadedData={(event) => {
          if (done > 0) event.currentTarget.currentTime = (done - 0.5) / fps;
        }}
      />

      <span className={styles.tag}>
        <i className={styles.pulse} aria-hidden />
        {done > 0
          ? "Model output · frames arriving"
          : "Lumen input · waiting for the first frame"}
      </span>

      <div className={styles.inputs}>
        <p className={styles.inputsTitle}>Model inputs</p>
        {[
          ["Lumen video", inputStill],
          ["Depth", depthSrc],
          ["Normals", normalsSrc],
          [`Keyframe · frame ${clip.keyframe_frame + 1}`, keyframeSrc],
        ].map(
          ([label, src]) =>
            src && (
              <figure key={label}>
                <img src={src} alt={label} />
                <figcaption>{label}</figcaption>
              </figure>
            ),
        )}
      </div>

      <div className={styles.hud}>
        <div className={styles.row}>
          <strong>Propagating look</strong>
          <span className={`mono ${styles.counter}`}>
            Frame {pad(done, width)} / {total}
          </span>
        </div>
        <div
          className={styles.strip}
          role="progressbar"
          aria-label="Frames done"
          aria-valuemin={0}
          aria-valuemax={total}
          aria-valuenow={done}
        >
          <div
            className={styles.fill}
            style={{ width: `${(done / total) * 100}%` }}
          />
          <span
            className={styles.marker}
            style={{ left: `${keyframeAt}%` }}
            title={`Keyframe: frame ${clip.keyframe_frame + 1}`}
          />
        </div>
        <div className={styles.row}>
          <span className={styles.stats}>
            {Math.round(stage.progress * 100)}%
            {rate && ` · ${rate.toFixed(1)} frames/s`}
            {secondsLeft !== undefined &&
              secondsLeft > 0 &&
              ` · about ${secondsLeft} s left`}
          </span>
          <span className={styles.simulated} data-sim-note>
            Simulated run · real frames
          </span>
        </div>
      </div>
    </div>
  );
}
