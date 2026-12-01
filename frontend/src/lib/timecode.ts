/** Non-drop-frame timecode, matching the backend's implementation. */

const pad = (value: number): string => String(value).padStart(2, "0");

export function framesToTimecode(frame: number, fps: number): string {
  const frames = frame % fps;
  const totalSeconds = Math.floor(frame / fps);
  const seconds = totalSeconds % 60;
  const minutes = Math.floor(totalSeconds / 60) % 60;
  const hours = Math.floor(totalSeconds / 3600);
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)}:${pad(frames)}`;
}

/** "5.0 s" style duration for a number of frames. */
export function framesToSeconds(frameCount: number, fps: number): string {
  return `${(frameCount / fps).toFixed(1)} s`;
}
