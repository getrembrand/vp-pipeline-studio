import { ArrowRight, Ban, Upload } from "lucide-react";
import clsx from "clsx";
import { type ChangeEvent, useRef } from "react";

import {
  useCancelJob,
  usePropagateJob,
  useReplaceJobKeyframe,
} from "@/api/queries";
import type { Clip, Job } from "@/api/types";
import { BackgroundFrame } from "@/components/BackgroundFrame";
import { ScenePreview } from "@/components/ScenePreview/ScenePreview";
import { hasStills, stillFor } from "@/components/ScenePreview/stills";
import { Button } from "@/components/ui";

import styles from "./steps.module.css";

const ACCEPT = ".png,.jpg,.jpeg,.webp,.exr,.tif,.tiff";

const fileName = (path: string) => path.split(/[\\/]/).pop() ?? path;

/**
 * The stop after step 1. The keyframe is shown next to the Lumen frame it was made from,
 * and the user decides: propagate it, or replace it with a path-traced still of their own.
 */
export function KeyframeStep({
  job,
  clip,
  flow = false,
}: {
  job: Job;
  clip: Clip;
  /** In a panel that scrolls: take the height the content needs, not the room left. */
  flow?: boolean;
}) {
  const propagate = usePropagateJob();
  const replace = useReplaceJobKeyframe();
  const cancel = useCancelJob();
  const fileInput = useRef<HTMLInputElement>(null);

  const keyframe = job.keyframe;
  const own = job.options.keyframe_source === "path_traced";
  const frame = keyframe?.frame_index ?? 0;
  const seconds = keyframe?.generation_seconds;
  const took = seconds != null ? ` in ${seconds.toFixed(1)} s` : "";
  const real = hasStills(clip);
  const lumenSrc = clip.stills.lumen;
  // The shot's still shows the frame the folder names. For a frame chosen on the
  // timeline, that frame of the background video is shown instead.
  const otherFrame =
    !own && keyframe !== null && keyframe.frame_index !== clip.keyframe_frame;
  const keyframeSrc =
    job.keyframe_url ?? stillFor(clip, "keyframe", job.options.keyframe_source);
  const pending = propagate.isPending || replace.isPending || cancel.isPending;
  const error = replace.error ?? propagate.error ?? cancel.error;

  const choose = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = ""; // so the same file can be chosen again
    if (file) replace.mutate({ jobId: job.id, file });
  };

  return (
    <div className={clsx(styles.decision, flow && styles.flow)}>
      <div className={styles.pairFit}>
        <div className={styles.pair}>
          <figure className={styles.picture}>
            {otherFrame ? (
              <BackgroundFrame clip={clip} frame={frame} />
            ) : lumenSrc || !real ? (
              <ScenePreview scene={clip.scene} pass="lumen" src={lumenSrc} />
            ) : (
              <div className={styles.noPicture}>
                No picture of the original background frame for this shot.
              </div>
            )}
            <figcaption>Original background · frame {frame}</figcaption>
          </figure>
          <figure className={`${styles.picture} ${styles.chosen}`}>
            {keyframeSrc || !real ? (
              <ScenePreview
                key={keyframeSrc}
                scene={clip.scene}
                pass="keyframe"
                src={keyframeSrc}
              />
            ) : (
              <div className={styles.noPicture}>
                {keyframe ? fileName(keyframe.path) : "The keyframe"} cannot be
                shown in a browser. It is still the keyframe that will be used.
              </div>
            )}
            <figcaption>
              {own ? "Your path-traced still" : "TraceLift keyframe"} · frame{" "}
              {frame}
            </figcaption>
          </figure>
        </div>
      </div>

      <div className={styles.question}>
        <div>
          <h3>Is this keyframe good?</h3>
          <p>
            {own
              ? `Using ${keyframe ? fileName(keyframe.path) : "your still"}. `
              : `Made by TraceLift${took} from the original background frame on the left. `}
            Its look is carried over all {clip.frame_count} frames in the next
            step.
          </p>
        </div>
        <div className={styles.buttons}>
          <Button
            variant="ghost"
            onClick={() => cancel.mutate(job.id)}
            disabled={pending}
          >
            <Ban size={14} /> Cancel
          </Button>
          <Button onClick={() => fileInput.current?.click()} disabled={pending}>
            <Upload size={14} />
            {replace.isPending
              ? "Uploading"
              : own
                ? "Upload another still"
                : "Not good: upload my own PT keyframe"}
          </Button>
          <Button
            variant="primary"
            onClick={() => propagate.mutate(job.id)}
            disabled={pending}
          >
            Good: propagate <ArrowRight size={14} />
          </Button>
        </div>
        <input
          ref={fileInput}
          className={styles.hiddenInput}
          type="file"
          accept={ACCEPT}
          aria-label="Path-traced keyframe file"
          onChange={choose}
        />
      </div>
      {error && <p className={styles.error}>{error.message}</p>}
    </div>
  );
}
