import clsx from "clsx";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { useJobs, useTimeline } from "@/api/queries";
import type { Job, JobStatus } from "@/api/types";
import { hasStills } from "@/components/ScenePreview/stills";
import { Details, EmptyState, Panel, StatusBadge } from "@/components/ui";
import { QcTable } from "@/features/jobs/QcTable";
import { formatClock } from "@/lib/format";
import { JOB_STATUS } from "@/lib/status";
import { framesToTimecode } from "@/lib/timecode";

import { CompareViewer, hasVideo } from "./CompareViewer";
import styles from "./review.module.css";
import { ReviewForm } from "./ReviewForm";
import { VersionList, versionLabel } from "./VersionList";

const REVIEWABLE: ReadonlySet<JobStatus> = new Set([
  "awaiting_review",
  "approved",
  "rejected",
  "superseded",
]);
const ORIGINAL = "original";

/** Jobs waiting for a decision come first, then the ones already decided. */
function reviewQueue(jobs: Job[]): Job[] {
  const waiting = jobs.filter((job) => job.status === "awaiting_review");
  const decided = jobs.filter((job) => job.status !== "awaiting_review");
  return [...waiting, ...decided];
}

/** The reviewer's screen: compare the result with the original, then approve or send back. */
export function ReviewPage() {
  const { jobId } = useParams();
  const { data: jobs = [] } = useJobs();
  const { data: timeline } = useTimeline();

  const queue = reviewQueue(jobs.filter((job) => REVIEWABLE.has(job.status)));
  const job = queue.find((candidate) => candidate.id === jobId) ?? queue[0];
  const clip = timeline?.clips.find(
    (candidate) => candidate.id === job?.clip_id,
  );

  // Pin the selection in the URL. Otherwise a job finishing in the background would
  // move to the top of the queue and silently swap the shot under the reviewer.
  const navigate = useNavigate();
  const pinnedId = job && job.id !== jobId ? job.id : undefined;
  useEffect(() => {
    if (pinnedId) navigate(`/review/${pinnedId}`, { replace: true });
  }, [pinnedId, navigate]);

  // What the result is compared with: the original, or another version of the same shot.
  const [choice, setChoice] = useState({ jobId: "", against: ORIGINAL });

  if (!job || !clip || !timeline) {
    return (
      <EmptyState
        title="Nothing to review"
        hint="Results appear here when a job finishes and its clip is placed on V2."
      />
    );
  }

  const versions = jobs.filter((candidate) => candidate.clip_id === clip.id);
  const others = versions.filter(
    (candidate) => candidate.delivered && candidate.id !== job.id,
  );
  const against = others.find(
    (candidate) => choice.jobId === job.id && candidate.id === choice.against,
  );
  const onV2 = timeline.results.find((result) => result.clip_id === clip.id);

  return (
    <div className={styles.page}>
      <Panel title="Review queue" flush>
        <ul className={styles.queue}>
          {queue.map((item) => (
            <li key={item.id}>
              <Link
                to={`/review/${item.id}`}
                className={clsx(
                  styles.queueItem,
                  item.id === job.id && styles.queueItemActive,
                )}
              >
                <span className="mono">{item.clip_name}</span>
                <span className={styles.muted}>
                  v{String(item.version).padStart(2, "0")}
                </span>
                <StatusBadge status={JOB_STATUS[item.status]} />
              </Link>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel
        flush
        title={
          <div className={styles.title}>
            <span className="mono">{clip.name}</span>
            <span className={styles.muted}>{clip.set_name}</span>
          </div>
        }
        actions={
          <>
            {others.length > 0 && (
              <label className={styles.againstField}>
                Compare with
                <select
                  className={styles.against}
                  value={against?.id ?? ORIGINAL}
                  onChange={(event) =>
                    setChoice({ jobId: job.id, against: event.target.value })
                  }
                >
                  <option value={ORIGINAL}>V1 original</option>
                  {others.map((other) => (
                    <option key={other.id} value={other.id}>
                      {versionLabel(other)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <StatusBadge status={JOB_STATUS[job.status]} />
          </>
        }
      >
        <div className={styles.stage}>
          <CompareViewer
            key={`${job.id}:${against?.id ?? ORIGINAL}`}
            clip={clip}
            keyframe={job.options.keyframe_source}
            fps={timeline.fps}
            leftPass={against ? "comp_v2" : "comp_v1"}
            leftLabel={against ? versionLabel(against) : "V1 original"}
            rightLabel={`Result ${versionLabel(job)}`}
          />
          <p className={styles.caption}>
            Drag to compare.{" "}
            <span data-sim-note>
              {against
                ? "The model is simulated, so every version shows the same picture."
                : hasVideo(clip)
                  ? clip.videos_source
                  : hasStills(clip)
                    ? `Real frames from ${clip.stills_source}.`
                    : "Illustration, not model output."}
            </span>
          </p>
        </div>
      </Panel>

      <div className={styles.side}>
        <Panel title="Decision">
          {job.status === "awaiting_review" ? (
            <ReviewForm key={job.id} job={job} />
          ) : job.status === "superseded" ? (
            <p className={styles.muted}>
              This version was taken off V2 before anyone reviewed it. Restore
              it to review it.
            </p>
          ) : (
            job.review && (
              <Details
                items={[
                  [
                    "Decision",
                    job.review.decision === "approve"
                      ? "Approved"
                      : "Sent back",
                  ],
                  ["By", job.review.reviewer],
                  ["At", formatClock(job.review.at)],
                  ["Note", job.review.note ?? "None"],
                ]}
              />
            )
          )}
        </Panel>
        <Panel title="Versions">
          <VersionList
            clip={clip}
            versions={versions}
            onV2={onV2}
            selectedId={job.id}
          />
        </Panel>
        <Panel title="Delivery checks">
          <QcTable checks={job.qc_checks} />
        </Panel>
        <Panel title="Shot">
          <Details
            items={[
              [
                "In",
                <span className="mono">
                  {framesToTimecode(clip.start_frame, timeline.fps)}
                </span>,
              ],
              ["Length", `${clip.frame_count} frames`],
              [
                "Format",
                `${clip.codec}, ${clip.bit_depth}-bit, ${clip.colourspace}`,
              ],
              [
                "Keyframe",
                job.options.keyframe_source === "path_traced"
                  ? "Path-traced"
                  : "Image model",
              ],
              ["Job", <Link to={`/jobs/${job.id}`}>Open job detail</Link>],
            ]}
          />
        </Panel>
      </div>
    </div>
  );
}
