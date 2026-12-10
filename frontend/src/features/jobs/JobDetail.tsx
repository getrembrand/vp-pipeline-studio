import { Ban, ListChecks, RefreshCw } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { isPresenting } from "@/app/presentation";
import { useCancelJob, useRetryJob, useTimeline } from "@/api/queries";
import type {
  Job,
  JobOptions,
  QualityScore,
  StageDefinition,
  Worker,
} from "@/api/types";
import { Button, Details, Panel, StatusBadge } from "@/components/ui";
import { formatClock } from "@/lib/format";
import { KeyframeStep } from "@/features/steps/KeyframeStep";
import { RelightButton } from "@/features/steps/RelightButton";
import { StepStrip } from "@/features/steps/StepStrip";
import {
  ATTENTION,
  isActive,
  isCancellable,
  isRetryable,
  JOB_STATUS,
} from "@/lib/status";

import styles from "./jobs.module.css";
import { QcTable } from "./QcTable";
import { StageList } from "./StageList";

const KEYFRAME_LABEL = {
  path_traced: "Path-traced",
  image_lora: "TraceLift",
} as const;

function lightingLabel(options: JobOptions): string {
  const look =
    options.lighting === "keep"
      ? "Kept as shot"
      : `Changed to ${options.time_of_day?.replace("_", " ")}`;
  return look;
}

interface JobDetailProps {
  job: Job;
  definitions: StageDefinition[];
  workers: Worker[];
  now: number;
}

function qualityLabel(quality: QualityScore): string {
  const value = quality.value.toFixed(3);
  if (quality.simulated) return `${value} (simulated, lower is closer)`;
  const baseline =
    quality.baseline != null
      ? `; Lumen alone ${quality.baseline.toFixed(3)}`
      : "";
  return `${value}${baseline}. ${quality.metric}. Lower is closer.`;
}

export function JobDetail({ job, definitions, workers, now }: JobDetailProps) {
  const navigate = useNavigate();
  const cancel = useCancelJob();
  const retry = useRetryJob();
  const worker = workers.find((candidate) => candidate.id === job.worker_id);
  const clip = useTimeline().data?.clips.find(
    (candidate) => candidate.id === job.clip_id,
  );

  return (
    <Panel
      title={
        <div className={styles.detailTitle}>
          <span className="mono">{job.clip_name}</span>
          <span className={styles.muted}>
            v{String(job.version).padStart(2, "0")}
          </span>
          <StatusBadge
            status={JOB_STATUS[job.status]}
            pulsing={isActive(job)}
          />
        </div>
      }
      actions={
        <div className={styles.rowActions}>
          {isCancellable(job) && (
            <Button
              size="small"
              variant="danger"
              onClick={() => cancel.mutate(job.id)}
              disabled={cancel.isPending}
            >
              <Ban size={12} /> Cancel
            </Button>
          )}
          {isRetryable(job) && (
            <Button
              size="small"
              onClick={() =>
                retry.mutate(job.id, {
                  onSuccess: (next) => navigate(`/jobs/${next.id}`),
                })
              }
              disabled={retry.isPending}
            >
              <RefreshCw size={12} /> Retry
            </Button>
          )}
          <RelightButton job={job} size="small" />
          {job.status === "awaiting_review" && (
            <Link to={`/review/${job.id}`}>
              <Button size="small" variant="primary">
                <ListChecks size={12} /> Review
              </Button>
            </Link>
          )}
        </div>
      }
    >
      <div className={styles.detail}>
        {job.error && <p className={styles.error}>{job.error}</p>}

        <StepStrip job={job} />
        {job.status === "keyframe_review" && clip && (
          <KeyframeStep job={job} clip={clip} flow />
        )}

        <Details
          items={[
            ["Dashboard", <StatusBadge status={ATTENTION[job.attention]} />],
            ["Keyframe", KEYFRAME_LABEL[job.options.keyframe_source]],
            ["Lighting", lightingLabel(job.options)],
            [
              "Foreground",
              job.options.relight_foreground ? "Relit by AI" : "As filmed",
            ],
            ...(isPresenting()
              ? []
              : [
                  [
                    "Quality score",
                    job.quality ? qualityLabel(job.quality) : "Not scored",
                  ] as [string, string],
                ]),
            [
              "Worker",
              worker
                ? `${worker.name} (${worker.gpu})`
                : "Waiting for a free worker",
            ],
            [
              "Output",
              job.output ? (
                <span className="mono">{job.output.path}</span>
              ) : (
                "Not delivered"
              ),
            ],
          ]}
        />

        <section>
          <h3>Stages</h3>
          <StageList job={job} definitions={definitions} now={now} />
        </section>

        <section>
          <h3>Delivery checks</h3>
          <QcTable checks={job.qc_checks} />
        </section>

        <section>
          <h3>Log</h3>
          <ul className={styles.log}>
            {job.logs.map((line, index) => (
              <li key={index}>
                <time className="mono">{formatClock(line.at)}</time>
                <span>{line.message}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </Panel>
  );
}
