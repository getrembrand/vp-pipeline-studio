import { Send } from "lucide-react";
import { useState } from "react";

import { useSubmitJobs, useSystem } from "@/api/queries";
import type {
  Clip,
  ClipPreflight,
  FaultInjection,
  KeyframeSource,
  LightingMode,
  TimeOfDay,
} from "@/api/types";
import { Button, EmptyState, Panel } from "@/components/ui";
import { pluralise } from "@/lib/format";

import styles from "./timeline.module.css";

const KEYFRAME_OPTIONS: Array<{
  value: KeyframeSource;
  label: string;
  hint: string;
}> = [
  {
    value: "image_lora",
    label: "TraceLift keyframe",
    hint: "The keyframe model gives one Lumen frame a path-traced look. Nothing to import, no path tracing.",
  },
  {
    value: "path_traced",
    label: "My own path-traced still",
    hint: "One path-traced still you import for the shot.",
  },
];

const TIME_OF_DAY_OPTIONS: Array<{ value: TimeOfDay; label: string }> = [
  { value: "midday", label: "Midday" },
  { value: "golden_hour", label: "Golden hour" },
  { value: "sunset", label: "Sunset" },
  { value: "dusk", label: "Dusk" },
  { value: "night", label: "Night" },
];

const FAULT_OPTIONS: Array<{ value: FaultInjection; label: string }> = [
  { value: "none", label: "None (normal run)" },
  { value: "short_output", label: "Model returns one frame too few" },
  { value: "model_timeout", label: "Model API times out" },
  { value: "stall", label: "Model stops responding (stalled)" },
  { value: "poor_quality", label: "Result scores badly (outlier)" },
  { value: "wrong_format", label: "Model returns 8-bit H.264 in sRGB" },
];

/** Mimics the panel a producer would use inside Resolve to start jobs. */
interface SubmitPanelProps {
  sendable: Clip[];
  preflight: ClipPreflight[];
}

/** What stops a shot from being sent, in a few words. Empty when nothing does. */
function blocker(
  preflight: ClipPreflight[],
  clipId: string,
  keyframe: KeyframeSource,
): string {
  const missing = preflight
    .find((item) => item.clip_id === clipId)
    // The user's own still is only needed when it is chosen: TraceLift makes one otherwise.
    ?.checks.filter(
      (check) =>
        check.status === "missing" ||
        (check.status === "optional" &&
          check.key === "keyframe" &&
          keyframe === "path_traced"),
    )
    .map((check) => check.label.toLowerCase());
  return missing?.length ? `Missing: ${missing.join(", ")}` : "";
}

export function SubmitPanel({ sendable, preflight }: SubmitPanelProps) {
  const submit = useSubmitJobs();
  const stepByStep = useSystem().data?.step_by_step ?? true;
  // Track exclusions rather than inclusions, so a newly marked shot is ticked by default.
  const [excluded, setExcluded] = useState<ReadonlySet<string>>(new Set());
  const [keyframeSource, setKeyframeSource] =
    useState<KeyframeSource>("image_lora");
  const [lighting, setLighting] = useState<LightingMode>("keep");
  const [timeOfDay, setTimeOfDay] = useState<TimeOfDay>("sunset");
  const [fault, setFault] = useState<FaultInjection>("none");

  // A shot with a gap in its inputs is never sent; the others still are.
  const chosen = sendable.filter(
    (clip) =>
      !excluded.has(clip.id) && !blocker(preflight, clip.id, keyframeSource),
  );

  const toggle = (clipId: string) =>
    setExcluded((current) => {
      const next = new Set(current);
      if (!next.delete(clipId)) next.add(clipId);
      return next;
    });

  const send = () =>
    submit.mutate(
      {
        clip_ids: chosen.map((clip) => clip.id),
        keyframe_source: keyframeSource,
        lighting,
        time_of_day: lighting === "change" ? timeOfDay : null,
        // Asked for later, as its own step, once the result has been seen.
        relight_foreground: false,
        fault,
      },
      { onSuccess: () => setFault("none") },
    );

  return (
    <Panel title="Send to pipeline">
      {sendable.length === 0 ? (
        <EmptyState
          title="No marked shots"
          hint="Select a shot and choose Mark for fix. Marked shots turn orange."
        />
      ) : (
        <div className={styles.submit}>
          <ul className={styles.shotList}>
            {sendable.map((clip) => {
              const blocked = blocker(preflight, clip.id, keyframeSource);
              return (
                <li key={clip.id}>
                  <label
                    className={styles.shotRow}
                    title={blocked || undefined}
                  >
                    <input
                      type="checkbox"
                      checked={!blocked && !excluded.has(clip.id)}
                      disabled={Boolean(blocked)}
                      onChange={() => toggle(clip.id)}
                    />
                    <span className="mono">{clip.name}</span>
                    <span
                      className={blocked ? styles.shotBlocked : styles.shotSet}
                    >
                      {blocked || clip.set_name}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>

          <fieldset className={styles.fieldset}>
            <legend>Keyframe</legend>
            {KEYFRAME_OPTIONS.map((option) => (
              <label key={option.value} className={styles.radioRow}>
                <input
                  type="radio"
                  name="keyframe-source"
                  checked={keyframeSource === option.value}
                  onChange={() => setKeyframeSource(option.value)}
                />
                <span>
                  {option.label}
                  <small>{option.hint}</small>
                </span>
              </label>
            ))}
          </fieldset>

          <fieldset className={styles.fieldset}>
            <legend>Lighting and time of day</legend>
            <label className={styles.radioRow}>
              <input
                type="radio"
                name="lighting"
                checked={lighting === "keep"}
                onChange={() => setLighting("keep")}
              />
              <span>Keep as shot</span>
            </label>
            <label className={styles.radioRow}>
              <input
                type="radio"
                name="lighting"
                checked={lighting === "change"}
                onChange={() => setLighting("change")}
              />
              <span>Change to</span>
              <select
                className={styles.inlineSelect}
                value={timeOfDay}
                disabled={lighting === "keep"}
                onChange={(event) =>
                  setTimeOfDay(event.target.value as TimeOfDay)
                }
                aria-label="Time of day"
              >
                {TIME_OF_DAY_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </fieldset>

          <label className={styles.field} data-sim-note>
            <span>Test a failure</span>
            <select
              value={fault}
              onChange={(event) =>
                setFault(event.target.value as FaultInjection)
              }
            >
              {FAULT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <Button
            variant="primary"
            block
            onClick={send}
            disabled={chosen.length === 0 || submit.isPending}
          >
            <Send size={14} />{" "}
            {stepByStep
              ? `Create keyframe for ${pluralise(chosen.length, "shot")}`
              : `Send ${pluralise(chosen.length, "shot")}`}
          </Button>
          {stepByStep && (
            <p className={styles.sendHint}>
              Step 1 of 3. The shot then waits for you: propagate the keyframe
              if it is good, or upload your own. Relighting the foreground is
              offered once the result is on V2.
            </p>
          )}
        </div>
      )}
    </Panel>
  );
}
