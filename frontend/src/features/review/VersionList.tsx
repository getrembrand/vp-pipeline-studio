import clsx from "clsx";
import { History } from "lucide-react";
import { Link } from "react-router-dom";

import { useRestoreJob } from "@/api/queries";
import type { Clip, Job, ResultClip } from "@/api/types";
import { Button, StatusBadge } from "@/components/ui";
import { formatClock } from "@/lib/format";
import { JOB_STATUS } from "@/lib/status";
import { toast } from "@/lib/toastStore";

import styles from "./review.module.css";

interface VersionListProps {
  clip: Clip;
  versions: Job[]; // every job of this shot, newest first
  onV2: ResultClip | undefined;
  selectedId: string;
}

export const versionLabel = (job: Pick<Job, "version">): string =>
  `v${String(job.version).padStart(2, "0")}`;

/** Every version made for a shot, which one is on V2, and a way back to an older one. */
export function VersionList({
  clip,
  versions,
  onV2,
  selectedId,
}: VersionListProps) {
  const restore = useRestoreJob();
  const busy = clip.status === "queued" || clip.status === "processing";

  return (
    <ul className={styles.versions}>
      {versions.map((job) => {
        const isOnV2 = onV2?.job_id === job.id;
        return (
          <li
            key={job.id}
            className={clsx(
              styles.version,
              job.id === selectedId && styles.versionActive,
            )}
          >
            <Link
              to={job.delivered ? `/review/${job.id}` : `/jobs/${job.id}`}
              className="mono"
            >
              {versionLabel(job)}
            </Link>
            <StatusBadge status={JOB_STATUS[job.status]} />
            {isOnV2 && <span className={styles.onV2}>On V2</span>}
            <span className={styles.versionMeta}>
              {job.finished_at ? formatClock(job.finished_at) : "Running"}
              {job.quality && (
                <span data-sim-note={job.quality.simulated ? "" : undefined}>
                  {` · score ${job.quality.value.toFixed(3)}`}
                </span>
              )}
            </span>
            {job.delivered && !isOnV2 && (
              <Button
                size="small"
                disabled={busy || restore.isPending}
                title={
                  busy
                    ? "Wait for the running job first"
                    : "Put this version back on V2"
                }
                onClick={() =>
                  restore.mutate(job.id, {
                    onSuccess: () =>
                      toast.info(
                        `${clip.name} ${versionLabel(job)} is back on V2 for review.`,
                      ),
                  })
                }
              >
                <History size={14} /> Restore
              </Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
