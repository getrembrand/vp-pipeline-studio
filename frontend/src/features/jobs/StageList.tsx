import clsx from "clsx";
import { Check, Circle, Loader2, Minus, X } from "lucide-react";

import { isPresenting } from "@/app/presentation";
import type { Job, StageDefinition, StageRun, StageStatus } from "@/api/types";
import { EvidenceBadge, ProgressBar } from "@/components/ui";
import { formatDuration, secondsBetween } from "@/lib/format";

import styles from "./jobs.module.css";

const ICON: Record<StageStatus, JSX.Element> = {
  pending: <Circle size={12} />,
  running: <Loader2 size={14} className={styles.spin} />,
  passed: <Check size={14} />,
  failed: <X size={14} />,
  skipped: <Minus size={14} />,
};

function elapsed(run: StageRun, now: number): string | null {
  if (!run.started_at) return null;
  return formatDuration(secondsBetween(run.started_at, run.finished_at, now));
}

/** How long the model took to generate this job's keyframe, in words. */
function keyframeTime(job: Job, run: StageRun): string {
  const seconds = job.keyframe?.generation_seconds;
  if (seconds != null)
    return `Processing time: the model generated this keyframe in ${seconds.toFixed(1)} s (measured)`;
  if (job.keyframe?.source === "path_traced")
    return "Processing time: none. Your own still is used; nothing was generated.";
  if (run.status === "running")
    return "Processing time: measured when the model returns the keyframe";
  return "Processing time: not measured yet";
}

/** How long the model took to propagate this job's keyframe, in words. */
function propagationTime(run: StageRun): string {
  const measured = run.details.find(
    (detail) => detail.label === "Processing time",
  )?.value;
  if (measured)
    return `Processing time: the model made this propagation in ${measured} (measured)`;
  if (run.status === "running")
    return "Processing time: measured when the model returns the video";
  return "Processing time: not measured yet";
}

interface StageListProps {
  job: Job;
  definitions: StageDefinition[];
  now: number;
}

/** The pipeline as a vertical stepper: what each step is, how it went, how sure we are of it. */
export function StageList({ job, definitions, now }: StageListProps) {
  return (
    <ol className={styles.stages}>
      {job.stages.map((run) => {
        const definition = definitions.find(
          (candidate) => candidate.key === run.key,
        );
        return (
          <li
            key={run.key}
            className={clsx(styles.stageRow, styles[run.status])}
          >
            <span className={styles.stageIcon}>{ICON[run.status]}</span>
            <div className={styles.stageBody}>
              <div className={styles.stageHead}>
                <span className={styles.stageTitle}>
                  {definition?.title ?? run.key}
                </span>
                <span className={styles.stageSystem}>{definition?.system}</span>
                <span className={styles.stageTime}>{elapsed(run, now)}</span>
              </div>
              <p className={styles.stageMessage}>
                {run.message &&
                !(isPresenting() && /simulated/i.test(run.message))
                  ? run.message
                  : definition?.description}
              </p>
              {definition && (
                <p className={styles.stageFlow}>
                  <span>In</span> {definition.inputs.join(" · ")}
                  <br />
                  <span>Out</span> {definition.outputs.join(" · ")}
                </p>
              )}
              {run.details.length > 0 && (
                <dl className={styles.stageDetails}>
                  {run.details.map((detail) => (
                    <div key={detail.label}>
                      <dt>{detail.label}</dt>
                      <dd className="mono">{detail.value}</dd>
                    </div>
                  ))}
                </dl>
              )}
              {run.status === "running" && (
                <ProgressBar
                  value={run.progress}
                  color="var(--state-processing)"
                />
              )}
              {run.key === "keyframe" ? (
                // The two model steps show their own measured time, not an estimate.
                <div className={styles.stageMeta}>
                  <span>{keyframeTime(job, run)}</span>
                </div>
              ) : run.key === "propagate" ? (
                <div className={styles.stageMeta}>
                  <span>{propagationTime(run)}</span>
                </div>
              ) : (
                definition && (
                  <div className={styles.stageMeta}>
                    <EvidenceBadge evidence={definition.evidence} />
                    <span>Real system: {definition.real_estimate}</span>
                  </div>
                )
              )}
              {definition?.open_decision && run.key !== "propagate" && (
                <p className={styles.openDecision}>
                  Open decision: {definition.open_decision}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
