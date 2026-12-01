import { type FormEvent, useState } from "react";

import { useImportKeyframe, useRemoveKeyframe } from "@/api/queries";
import type { Clip } from "@/api/types";
import { Button } from "@/components/ui";

import styles from "./import.module.css";

const ACCEPT = ".png,.jpg,.jpeg,.webp,.exr,.tif,.tiff";

interface KeyframeImportProps {
  clip: Clip;
  onDone: () => void;
}

/**
 * Lets the user give the path-traced still for a shot. The app is not connected to
 * Unreal, so it cannot render this frame itself.
 */
export function KeyframeImport({ clip, onDone }: KeyframeImportProps) {
  const importKeyframe = useImportKeyframe();
  const removeKeyframe = useRemoveKeyframe();
  const [file, setFile] = useState<File>();
  const [frame, setFrame] = useState("");

  const frameNumber = frame.trim() ? Number(frame) : undefined;
  const frameIsValid =
    frameNumber === undefined ||
    (Number.isInteger(frameNumber) &&
      frameNumber >= 1 &&
      frameNumber <= clip.frame_count);
  const pending = importKeyframe.isPending || removeKeyframe.isPending;
  const error = importKeyframe.error ?? removeKeyframe.error;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!file || !frameIsValid) return;
    importKeyframe.mutate(
      // The screen counts frames from 1, the API from 0.
      {
        clipId: clip.id,
        file,
        frameIndex: frameNumber === undefined ? undefined : frameNumber - 1,
      },
      { onSuccess: onDone },
    );
  };

  return (
    <form className={styles.keyframeForm} onSubmit={submit}>
      <input
        type="file"
        accept={ACCEPT}
        aria-label="Path-traced keyframe file"
        onChange={(event) => setFile(event.target.files?.[0])}
      />
      <label className={styles.frameField}>
        <span>Frame</span>
        <input
          type="number"
          min={1}
          max={clip.frame_count}
          value={frame}
          placeholder="auto"
          aria-invalid={!frameIsValid}
          onChange={(event) => setFrame(event.target.value)}
        />
        <span>of {clip.frame_count}</span>
      </label>
      <div className={styles.keyframeActions}>
        <Button
          type="submit"
          size="small"
          disabled={!file || !frameIsValid || pending}
        >
          {importKeyframe.isPending ? "Importing" : "Import"}
        </Button>
        {clip.keyframe_path && (
          <Button
            size="small"
            variant="ghost"
            disabled={pending}
            onClick={() =>
              removeKeyframe.mutate(clip.id, { onSuccess: onDone })
            }
          >
            Remove
          </Button>
        )}
        <Button size="small" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
      <p className={styles.keyframeHint}>
        {error
          ? error.message
          : "One path-traced still of this shot. Leave Frame empty to read it from a timecode in the file name; without one, frame 1 is used."}
      </p>
    </form>
  );
}
