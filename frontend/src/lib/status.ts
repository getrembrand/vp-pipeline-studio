/** Single source of truth for how each state is named and coloured in the UI. */

import type {
  Attention,
  ClipStatus,
  Evidence,
  Job,
  JobStatus,
  PairStatus,
  StageRun,
} from "@/api/types";

export interface StatusStyle {
  label: string;
  color: string; // a CSS custom property reference
}

export const CLIP_STATUS: Record<ClipStatus, StatusStyle> = {
  untouched: { label: "Untouched", color: "var(--state-untouched)" },
  marked: { label: "Marked for fix", color: "var(--state-marked)" },
  queued: { label: "Queued", color: "var(--state-queued)" },
  processing: { label: "Processing", color: "var(--state-processing)" },
  in_review: { label: "In review", color: "var(--state-review)" },
  approved: { label: "Approved", color: "var(--state-approved)" },
  rejected: { label: "Rejected", color: "var(--state-rejected)" },
};

export const JOB_STATUS: Record<JobStatus, StatusStyle> = {
  queued: { label: "Queued", color: "var(--state-queued)" },
  running: { label: "Running", color: "var(--state-processing)" },
  keyframe_review: {
    label: "Check the keyframe",
    color: "var(--state-review)",
  },
  awaiting_review: { label: "Awaiting review", color: "var(--state-review)" },
  approved: { label: "Approved", color: "var(--state-approved)" },
  rejected: { label: "Rejected", color: "var(--state-rejected)" },
  failed: { label: "Failed", color: "var(--state-failed)" },
  cancelled: { label: "Cancelled", color: "var(--state-untouched)" },
  superseded: { label: "Replaced on V2", color: "var(--state-untouched)" },
};

/** Dashboard states, worded as in Whisper's document. */
export const ATTENTION: Record<Attention, StatusStyle> = {
  none: { label: "Nothing to do", color: "var(--state-untouched)" },
  in_progress: { label: "In progress", color: "var(--state-processing)" },
  stalled: { label: "Stalled", color: "var(--state-queued)" },
  creative_decision: {
    label: "Creative decision",
    color: "var(--state-review)",
  },
  technical_decision: {
    label: "Technical decision",
    color: "var(--state-marked)",
  },
  broken: { label: "Broken", color: "var(--state-failed)" },
  outlier: { label: "Outlier", color: "var(--state-rejected)" },
};

export const PAIR_STATUS: Record<PairStatus, StatusStyle> = {
  needs_tuning: { label: "Needs tuning", color: "var(--state-marked)" },
  awaiting_gate: { label: "At the gate", color: "var(--state-review)" },
  accepted: { label: "Accepted", color: "var(--state-approved)" },
  rejected: { label: "Rejected", color: "var(--state-rejected)" },
};

export const EVIDENCE: Record<Evidence, StatusStyle & { meaning: string }> = {
  fact: {
    label: "Fact",
    color: "var(--evidence-fact)",
    meaning: "Works today, independent of the proposal.",
  },
  reported: {
    label: "Rembrand-reported",
    color: "var(--evidence-reported)",
    meaning: "Measured by Rembrand, not yet verified by Whisper.",
  },
  proposal: {
    label: "Rembrand proposal",
    color: "var(--evidence-proposal)",
    meaning: "The proposed method. Not accepted yet.",
  },
  plan: {
    label: "Planned",
    color: "var(--evidence-plan)",
    meaning: "Planned integration. Not built.",
  },
};

const ACTIVE_JOB_STATUSES: ReadonlySet<JobStatus> = new Set([
  "queued",
  "running",
]);
const RETRYABLE_JOB_STATUSES: ReadonlySet<JobStatus> = new Set([
  "failed",
  "cancelled",
  "rejected",
]);

export const isActive = (job: Job): boolean =>
  ACTIVE_JOB_STATUSES.has(job.status);
/** A job that waits on its keyframe has no worker, but can still be called off. */
export const isCancellable = (job: Job): boolean =>
  isActive(job) || job.status === "keyframe_review";
export const isRetryable = (job: Job): boolean =>
  RETRYABLE_JOB_STATUSES.has(job.status);

/** Overall progress of a job, as the share of stages completed (0 to 1). */
export function jobProgress(job: Job): number {
  const done = job.stages.reduce(
    // A skipped stage has nothing left to do, so it counts as done.
    (sum, stage) =>
      sum +
      (stage.status === "passed" || stage.status === "skipped"
        ? 1
        : stage.progress),
    0,
  );
  return job.stages.length ? done / job.stages.length : 0;
}

export function currentStage(job: Job): StageRun | undefined {
  return (
    job.stages.find((stage) => stage.status === "running") ??
    job.stages.find((stage) => stage.status === "failed")
  );
}

/** The newest job for a clip. `jobs` must be sorted newest first, as the API returns them. */
export function latestJobForClip(jobs: Job[], clipId: string): Job | undefined {
  return jobs.find((job) => job.clip_id === clipId);
}
