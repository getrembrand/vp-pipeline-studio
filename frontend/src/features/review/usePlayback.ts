import {
  type RefObject,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

export const PLAYBACK_RATES = [0.25, 0.5, 1] as const;

export interface Playback {
  frame: number; // 0-based index of the frame on screen
  playing: boolean;
  loop: boolean;
  rate: number;
  seek: (frame: number) => void;
  step: (delta: number) => void;
  toggle: () => void;
  setLoop: (loop: boolean) => void;
  setRate: (rate: number) => void;
}

/**
 * Plays several videos of the same shot as one: same frame, same speed.
 *
 * The first video is the master clock. While playing, the others are pulled back onto it
 * whenever they drift by more than half a frame. While paused, every video is parked in
 * the middle of the chosen frame, so a step is always exactly one frame.
 */
export function usePlayback(
  videos: ReadonlyArray<RefObject<HTMLVideoElement>>,
  fps: number,
  frameCount: number,
): Playback {
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [loop, setLoop] = useState(true);
  const [rate, setRate] = useState(1);
  const lastFrame = Math.max(0, frameCount - 1);

  // Read by the animation loop, which must not restart when these change.
  const loopRef = useRef(loop);
  loopRef.current = loop;
  const videosRef = useRef(videos);
  videosRef.current = videos;

  const elements = useCallback(
    () =>
      videosRef.current.flatMap((ref) => (ref.current ? [ref.current] : [])),
    [],
  );

  const park = useCallback(
    (target: number) => {
      const clamped = Math.min(lastFrame, Math.max(0, Math.round(target)));
      for (const video of elements()) video.currentTime = (clamped + 0.5) / fps;
      setFrame(clamped);
    },
    [elements, fps, lastFrame],
  );

  const pause = useCallback(() => {
    const [master] = elements();
    for (const video of elements()) video.pause();
    setPlaying(false);
    if (master) park(Math.floor(master.currentTime * fps));
  }, [elements, fps, park]);

  const play = useCallback(() => {
    const all = elements();
    const [master] = all;
    if (!master) return;
    const restart = master.ended || frame >= lastFrame;
    for (const video of all) {
      if (restart) video.currentTime = 0;
      video.playbackRate = rate;
      void video.play().catch(() => undefined); // a pause() right after play() rejects it
    }
    setPlaying(true);
  }, [elements, frame, lastFrame, rate]);

  useEffect(() => {
    for (const video of elements()) video.playbackRate = rate;
  }, [elements, rate]);

  useEffect(() => {
    if (!playing) return;
    let request = 0;
    const tick = () => {
      const [master, ...followers] = elements();
      if (!master) return;
      if (master.ended) {
        if (!loopRef.current) {
          for (const video of followers) video.pause();
          setPlaying(false);
          park(lastFrame);
          return;
        }
        for (const video of [master, ...followers]) {
          video.currentTime = 0;
          void video.play().catch(() => undefined);
        }
      }
      for (const video of followers) {
        if (Math.abs(video.currentTime - master.currentTime) > 0.5 / fps) {
          video.currentTime = master.currentTime;
        }
      }
      setFrame(Math.min(lastFrame, Math.floor(master.currentTime * fps)));
      request = requestAnimationFrame(tick);
    };
    request = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(request);
  }, [elements, fps, lastFrame, park, playing]);

  const seek = useCallback(
    (target: number) => {
      if (playing) {
        for (const video of elements()) video.pause();
        setPlaying(false);
      }
      park(target);
    },
    [elements, park, playing],
  );

  return {
    frame,
    playing,
    loop,
    rate,
    seek,
    step: (delta) => seek(frame + delta),
    toggle: playing ? pause : play,
    setLoop,
    setRate,
  };
}
