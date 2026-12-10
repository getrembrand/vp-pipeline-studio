import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router-dom";

import type { Clip, Job, StageDefinition } from "@/api/types";
import {
  type Pass,
  ScenePreview,
} from "@/components/ScenePreview/ScenePreview";
import {
  hasStills,
  isStripTile,
  stillFor,
  videoFor,
} from "@/components/ScenePreview/stills";
import { Button, EmptyState, Panel, ProgressBar } from "@/components/ui";
import { KeyframeStep } from "@/features/steps/KeyframeStep";
import { canRelight, RelightButton } from "@/features/steps/RelightButton";
import { StepStrip } from "@/features/steps/StepStrip";
import { framesToTimecode } from "@/lib/timecode";
import { currentStage, jobProgress } from "@/lib/status";

import {
  type Availability,
  availability,
  VIEW_OPTIONS,
  type ViewMode,
} from "./passes";
import { PropagationView } from "./PropagationView";
import stepStyles from "@/features/steps/steps.module.css";

import styles from "./timeline.module.css";

const UNAVAILABLE: Record<Exclude<Availability, "ready">, string> = {
  not_produced: "Not produced yet. Send the shot first.",
  not_in_documents: "There is no picture of this view for this shot.",
};

interface ViewerProps {
  clip: Clip | undefined;
  fps: number;
  hasResult: boolean;
  latestJob: Job | undefined;
  stages: StageDefinition[];
}

export function Viewer({
  clip,
  fps,
  hasResult,
  latestJob,
  stages,
}: ViewerProps) {
  const [mode, setMode] = useState<ViewMode>("auto");

  if (!clip) {
    return (
      <Panel title="Viewer" className={styles.viewer}>
        <EmptyState
          title="No shot selected"
          hint="Click a clip on the timeline below."
        />
      </Panel>
    );
  }

  const keyframe = latestJob?.options.keyframe_source ?? "image_lora";
  const stateOf = (option: (typeof VIEW_OPTIONS)[number]) =>
    availability(option, clip, latestJob, keyframe);
  const selected =
    VIEW_OPTIONS.find((option) => option.mode === mode) ?? VIEW_OPTIONS[0]!;
  // If the chosen image does not exist (for example after a reset), fall back to the viewer.
  const active = stateOf(selected) === "ready" ? selected : VIEW_OPTIONS[0]!;
  const pass: Pass =
    active.mode === "auto" ? (hasResult ? "comp_v2" : "comp_v1") : active.mode;
  const showingResult = active.mode === "auto" && hasResult;
  const real = hasStills(clip);

  const running = latestJob?.status === "running" ? latestJob : undefined;
  const runningStage = running && currentStage(running);
  // While the model works on a shot whose output is a real file, show its frames arriving.
  const outputVideo = clip.videos[`result_${keyframe}`];
  const propagating =
    runningStage?.key === "propagate" &&
    runningStage.status === "running" &&
    outputVideo
      ? runningStage
      : undefined;
  const videoSrc = videoFor(clip, pass, keyframe);
  // The job's own keyframe is the one shown: it may be a still uploaded during the run.
  const stillSrc =
    (pass === "keyframe" ? latestJob?.keyframe_url : null) ??
    stillFor(clip, pass, keyframe);
  // The job stops here until the user has looked at the keyframe.
  const deciding =
    latestJob?.status === "keyframe_review" ? latestJob : undefined;
  const showSteps =
    latestJob &&
    !["approved", "rejected", "cancelled", "superseded"].includes(
      latestJob.status,
    );
  const runningTitle = stages.find(
    (stage) => stage.key === runningStage?.key,
  )?.title;

  return (
    <Panel
      className={styles.viewer}
      flush
      title={
        <div className={styles.viewerTitle}>
          <span className={styles.clipName}>{clip.name}</span>
          <span className="mono">
            {framesToTimecode(clip.start_frame, fps)}
          </span>
        </div>
      }
      actions={
        <div className={styles.tabs} role="tablist" aria-label="Image to show">
          {VIEW_OPTIONS.map((option) => {
            const state = stateOf(option);
            const available = state === "ready";
            return (
              <button
                key={option.mode}
                role="tab"
                aria-selected={option.mode === active.mode}
                className={clsx(
                  styles.tab,
                  option.mode === active.mode && styles.tabActive,
                )}
                disabled={!available}
                title={state === "ready" ? option.caption : UNAVAILABLE[state]}
                onClick={() => setMode(option.mode)}
              >
                {option.label}
              </button>
            );
          })}
        </div>
      }
    >
      <div className={styles.stage}>
        {showSteps && <StepStrip job={latestJob} />}
        {deciding ? (
          <KeyframeStep job={deciding} clip={clip} />
        ) : (
          <>
            <div className={styles.fit}>
              <div className={styles.frame}>
                {propagating && outputVideo ? (
                  <PropagationView
                    clip={clip}
                    fps={fps}
                    stage={propagating}
                    outputSrc={outputVideo}
                    inputStill={clip.stills.lumen}
                    keyframeFrame={
                      latestJob?.keyframe?.frame_index ?? clip.keyframe_frame
                    }
                    keyframeSrc={
                      latestJob?.keyframe_url ??
                      stillFor(clip, "keyframe", keyframe)
                    }
                  />
                ) : videoSrc ? (
                  <video
                    key={videoSrc}
                    className={styles.image}
                    src={videoSrc}
                    poster={stillSrc}
                    controls
                    loop
                    muted
                    playsInline
                    preload="metadata"
                  />
                ) : (
                  <ScenePreview
                    scene={clip.scene}
                    pass={pass}
                    src={stillSrc}
                    className={styles.image}
                  />
                )}
                {!propagating && (
                  <span className={styles.frameTag}>
                    {active.mode === "auto"
                      ? showingResult
                        ? "V2 result"
                        : "V1 original"
                      : active.label}
                  </span>
                )}
                {running && !propagating && (
                  <div className={styles.overlay}>
                    <span>{runningTitle ?? "Starting"}</span>
                    <ProgressBar
                      value={jobProgress(running)}
                      color="var(--state-processing)"
                    />
                  </div>
                )}
              </div>
            </div>
            <p className={styles.caption}>
              {active.caption}{" "}
              <span className={styles.disclaimer} data-sim-note>
                {real &&
                pass === "keyframe" &&
                keyframe === "path_traced" &&
                clip.keyframe_url
                  ? `The keyframe imported for this shot (frame ${clip.keyframe_frame}).`
                  : real && pass === "keyframe" && clip.keyframe_url
                    ? `Stand-in for TraceLift: the path-traced still from the shot folder (frame ${clip.keyframe_frame}), which is what the model is trained to produce.`
                    : propagating
                      ? "The run is simulated. The frames are the path-traced video from the shot folder, which is what the model is trained to produce."
                      : clip.model_output_path && pass === "result"
                        ? "Stand-in for the model: the path-traced video from the shot folder, as a web copy."
                        : clip.model_output_path && pass === "comp_v2"
                          ? "Made by this app: the plate over that video through the matte, with a plain green despill."
                          : clip.model_output_path && pass === "comp_v1"
                            ? "Made by this app: the plate over the Lumen render through the matte, with a plain green despill."
                            : videoSrc
                              ? `From ${clip.videos_source}.`
                              : real
                                ? `Real frame from ${clip.stills_source}.${
                                    isStripTile(clip, pass)
                                      ? " Cut from a small comparison strip, so it is soft."
                                      : ""
                                  }`
                                : "Illustration, not model output."}
              </span>
            </p>
            {latestJob && canRelight(latestJob) && hasResult && (
              <div className={stepStyles.next}>
                <span>
                  The result is on V2. Good background, but the actors do not
                  sit in it?
                </span>
                <RelightButton job={latestJob} size="small" />
                <Link to={`/review/${latestJob.id}`}>
                  <Button size="small" variant="primary">
                    Review result
                  </Button>
                </Link>
              </div>
            )}
          </>
        )}
      </div>
    </Panel>
  );
}
