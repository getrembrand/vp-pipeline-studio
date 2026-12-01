import { Flag, FlagOff } from "lucide-react";
import { Link } from "react-router-dom";

import { useMarkClip } from "@/api/queries";
import type { Clip, ClipPreflight, ClipStatus, Job } from "@/api/types";
import {
  Button,
  Details,
  EmptyState,
  Panel,
  StatusBadge,
} from "@/components/ui";
import { InputsList } from "@/features/import/InputsList";
import { CLIP_STATUS } from "@/lib/status";
import { framesToSeconds, framesToTimecode } from "@/lib/timecode";

import styles from "./timeline.module.css";

const CAN_MARK: ReadonlySet<ClipStatus> = new Set([
  "untouched",
  "approved",
  "rejected",
]);
const CAN_UNMARK: ReadonlySet<ClipStatus> = new Set(["marked", "rejected"]);
const BUSY: ReadonlySet<ClipStatus> = new Set(["queued", "processing"]);

interface InspectorProps {
  clip: Clip | undefined;
  fps: number;
  latestJob: Job | undefined;
  preflight: ClipPreflight | undefined;
  /** True when the shots' files are real paths that can be checked and corrected. */
  filesOnDisk: boolean;
}

export function Inspector({
  clip,
  fps,
  latestJob,
  preflight,
  filesOnDisk,
}: InspectorProps) {
  const markClip = useMarkClip();

  if (!clip) {
    return (
      <Panel title="Inspector">
        <EmptyState title="Nothing selected" />
      </Panel>
    );
  }

  const setMarked = (marked: boolean) =>
    markClip.mutate({ clipId: clip.id, marked });
  const endFrame = clip.start_frame + clip.frame_count;

  return (
    <Panel
      title="Inspector"
      actions={
        <StatusBadge
          status={CLIP_STATUS[clip.status]}
          pulsing={BUSY.has(clip.status)}
        />
      }
    >
      <div className={styles.inspector}>
        <Details
          items={[
            ["Shot", <span className="mono">{clip.name}</span>],
            ["Set", clip.set_name],
            ["Camera", clip.camera],
            [
              "In",
              <span className="mono">
                {framesToTimecode(clip.start_frame, fps)}
              </span>,
            ],
            [
              "Out",
              <span className="mono">{framesToTimecode(endFrame, fps)}</span>,
            ],
            [
              "Length",
              `${clip.frame_count} frames (${framesToSeconds(clip.frame_count, fps)})`,
            ],
            [
              "Format",
              `${clip.resolution.width}x${clip.resolution.height}, ${clip.colourspace}`,
            ],
            [
              "Pictures",
              clip.stills_source
                ? `Real frames: ${clip.stills_source}`
                : "Illustration",
            ],
          ]}
        />

        {preflight && (
          <InputsList
            key={clip.id}
            clip={clip}
            preflight={preflight}
            editable={filesOnDisk && !BUSY.has(clip.status)}
            canImportKeyframe={!BUSY.has(clip.status)}
          />
        )}

        {clip.note && <p className={styles.note}>{clip.note}</p>}

        <div className={styles.actions}>
          {CAN_MARK.has(clip.status) && (
            <Button
              variant="primary"
              onClick={() => setMarked(true)}
              disabled={markClip.isPending}
            >
              <Flag size={14} /> Mark for fix
            </Button>
          )}
          {CAN_UNMARK.has(clip.status) && (
            <Button
              onClick={() => setMarked(false)}
              disabled={markClip.isPending}
            >
              <FlagOff size={14} /> Remove mark
            </Button>
          )}
          {clip.status === "in_review" && latestJob && (
            <Link to={`/review/${latestJob.id}`}>
              <Button variant="primary">Review result</Button>
            </Link>
          )}
          {latestJob && (
            <Link to={`/jobs/${latestJob.id}`}>
              <Button variant="ghost">Open job</Button>
            </Link>
          )}
        </div>
      </div>
    </Panel>
  );
}
