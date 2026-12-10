import clsx from "clsx";
import { Check } from "lucide-react";

import type { Job, StageKey } from "@/api/types";

import styles from "./steps.module.css";

type StepState = "todo" | "now" | "done" | "failed";

const stageStatus = (job: Job, key: StageKey) =>
  job.stages.find((stage) => stage.key === key)?.status;

/** Where a shot is on its way: keyframe, then propagation, then the optional relight. */
function states(job: Job): [StepState, StepState, StepState] {
  const keyframe = stageStatus(job, "keyframe");
  const delivered = job.delivered && stageStatus(job, "deliver") === "passed";
  const relight = stageStatus(job, "relight_foreground");
  const relighting =
    relight === "running" || (relight === "passed" && !delivered);

  const first: StepState =
    keyframe === "failed"
      ? "failed"
      : keyframe !== "passed" || job.status === "keyframe_review"
        ? "now"
        : "done";
  const second: StepState =
    first !== "done"
      ? "todo"
      : job.status === "failed"
        ? "failed"
        : delivered || relighting || relight === "passed"
          ? "done"
          : "now";
  const third: StepState =
    relight === "passed" && delivered
      ? "done"
      : relighting
        ? "now"
        : relight === "failed"
          ? "failed"
          : "todo";
  return [first, second, third];
}

const STEPS = ["Create keyframe", "Propagate", "Relight foreground · optional"];

export function StepStrip({ job }: { job: Job }) {
  const current = states(job);
  return (
    <ol className={styles.strip} aria-label="Steps of this shot">
      {STEPS.map((label, index) => {
        const state = current[index]!;
        return (
          <li
            key={label}
            className={clsx(state !== "todo" && styles[state])}
            aria-current={state === "now" ? "step" : undefined}
          >
            <span className={styles.dot}>
              {state === "done" ? <Check size={12} /> : index + 1}
            </span>
            {label}
          </li>
        );
      })}
    </ol>
  );
}
