import {
  ChevronLeft,
  ChevronRight,
  Pause,
  Play,
  Repeat,
  SkipBack,
} from "lucide-react";

import { Button } from "@/components/ui";
import { framesToTimecode } from "@/lib/timecode";

import styles from "./review.module.css";
import { PLAYBACK_RATES, type Playback } from "./usePlayback";

interface TransportProps {
  playback: Playback;
  startFrame: number; // timeline frame of the shot's first frame
  frameCount: number;
  fps: number;
}

/** Play, step and scrub controls under the compare viewer. */
export function Transport({
  playback,
  startFrame,
  frameCount,
  fps,
}: TransportProps) {
  const { frame, playing, loop, rate } = playback;
  const digits = String(frameCount).length;

  return (
    <div className={styles.transport}>
      <div className={styles.transportButtons}>
        <Button
          size="small"
          variant="ghost"
          onClick={() => playback.seek(0)}
          title="First frame (Home)"
        >
          <SkipBack size={14} />
        </Button>
        <Button
          size="small"
          variant="ghost"
          onClick={() => playback.step(-1)}
          title="Back one frame (Left arrow)"
        >
          <ChevronLeft size={14} />
        </Button>
        <Button
          size="small"
          variant="primary"
          onClick={playback.toggle}
          title="Play or pause (Space)"
        >
          {playing ? <Pause size={14} /> : <Play size={14} />}
          {playing ? "Pause" : "Play"}
        </Button>
        <Button
          size="small"
          variant="ghost"
          onClick={() => playback.step(1)}
          title="Forward one frame (Right arrow)"
        >
          <ChevronRight size={14} />
        </Button>
        <Button
          size="small"
          variant={loop ? "default" : "ghost"}
          onClick={() => playback.setLoop(!loop)}
          aria-pressed={loop}
          title="Loop the shot"
        >
          <Repeat size={14} /> Loop
        </Button>
      </div>

      <input
        className={styles.scrubber}
        type="range"
        min={0}
        max={frameCount - 1}
        value={frame}
        onChange={(event) => playback.seek(Number(event.target.value))}
        aria-label="Frame"
      />

      <span className={`mono ${styles.readout}`}>
        {String(frame).padStart(digits, "0")} / {frameCount - 1}
        <span className={styles.muted}>
          {framesToTimecode(startFrame + frame, fps)}
        </span>
      </span>

      <select
        className={styles.rate}
        value={rate}
        onChange={(event) => playback.setRate(Number(event.target.value))}
        aria-label="Playback speed"
      >
        {PLAYBACK_RATES.map((option) => (
          <option key={option} value={option}>
            {option}×
          </option>
        ))}
      </select>
    </div>
  );
}
