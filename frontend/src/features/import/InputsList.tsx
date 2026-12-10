import { type FormEvent, useState } from "react";

import { useKnownTakes, useSetClipInputs } from "@/api/queries";
import type { Clip, ClipInputs, ClipPreflight, InputCheck } from "@/api/types";
import { Button } from "@/components/ui";

import { CheckMark } from "./CheckMark";
import { KeyframeImport } from "./KeyframeImport";
import styles from "./import.module.css";

/** The checks a user can settle here, and the field each one writes. */
const EDITABLE: Partial<Record<InputCheck["key"], keyof ClipInputs>> = {
  unreal_take: "unreal_take",
  matte: "matte_path",
  camera_track: "camera_track_path",
};
const FILE_CHECKS: ReadonlySet<InputCheck["key"]> = new Set([
  "plate",
  "matte",
  "background",
  "camera_track",
]);

/** A found file is shown by its name; the full path is in the tooltip. */
function shortDetail(check: InputCheck): string {
  if (!FILE_CHECKS.has(check.key) || check.status === "missing")
    return check.detail;
  return check.detail.split("/").pop() ?? check.detail;
}

/** What a shot needs, and the optional keyframe. The Unreal take and camera track are not used. */
const SHOWN: ReadonlySet<InputCheck["key"]> = new Set([
  "plate",
  "matte",
  "background",
  "frame_range",
  "format",
  "keyframe",
]);

const TAKES_LIST = "known-unreal-takes";

interface InputsListProps {
  clip: Clip;
  preflight: ClipPreflight;
  /** False while the shot is being processed, or when its files are demo data. */
  editable: boolean;
  /** False while the shot is being processed. A keyframe can be imported on any timeline. */
  canImportKeyframe: boolean;
}

/** Pre-flight for one shot: what was found, what is missing, and a way to fix it in place. */
export function InputsList({
  clip,
  preflight,
  editable,
  canImportKeyframe,
}: InputsListProps) {
  const { data: takes = [] } = useKnownTakes();
  const setInputs = useSetClipInputs();
  const [editing, setEditing] = useState<InputCheck["key"]>();
  const [value, setValue] = useState("");

  const start = (check: InputCheck) => {
    const field = EDITABLE[check.key];
    setEditing(check.key);
    setValue(check.status === "missing" || !field ? "" : (clip[field] ?? ""));
  };
  const save = (event: FormEvent, field: keyof ClipInputs) => {
    event.preventDefault();
    setInputs.mutate(
      { clipId: clip.id, [field]: value.trim() },
      { onSuccess: () => setEditing(undefined) },
    );
  };

  return (
    <div>
      <p className={styles.inputsTitle}>
        Inputs · {preflight.ready ? "ready to send" : "not ready to send"}
      </p>
      <ul className={styles.inputs}>
        {preflight.checks
          .filter((check) => SHOWN.has(check.key) || check.status === "missing")
          .map((check) => {
            const field = EDITABLE[check.key];
            const isEditing = editing === check.key && field;
            return (
              <li key={check.key}>
                <CheckMark check={check} />
                <span className={styles.inputLabel}>
                  {check.label}
                  {check.key === "keyframe" && " (optional)"}
                </span>
                {check.key === "keyframe" && editing === "keyframe" ? (
                  <KeyframeImport
                    clip={clip}
                    onDone={() => setEditing(undefined)}
                  />
                ) : isEditing ? (
                  <form onSubmit={(event) => save(event, field)}>
                    <input
                      value={value}
                      onChange={(event) => setValue(event.target.value)}
                      list={
                        check.key === "unreal_take" ? TAKES_LIST : undefined
                      }
                      placeholder={
                        check.key === "unreal_take"
                          ? "Pick or type a take"
                          : "File path"
                      }
                      aria-label={check.label}
                      autoFocus
                    />
                    <Button
                      type="submit"
                      size="small"
                      disabled={!value.trim() || setInputs.isPending}
                    >
                      Save
                    </Button>
                    <Button
                      size="small"
                      variant="ghost"
                      onClick={() => setEditing(undefined)}
                    >
                      Cancel
                    </Button>
                  </form>
                ) : (
                  <>
                    <span
                      className={`mono ${styles.inputDetail}`}
                      title={check.detail}
                    >
                      {shortDetail(check)}
                    </span>
                    {check.key === "keyframe" && canImportKeyframe && (
                      <Button
                        size="small"
                        variant={clip.keyframe_path ? "ghost" : "default"}
                        onClick={() => setEditing("keyframe")}
                      >
                        {clip.keyframe_path ? "Change" : "Import"}
                      </Button>
                    )}
                    {editable && field && (
                      <Button
                        size="small"
                        variant={
                          check.status === "missing" ? "default" : "ghost"
                        }
                        onClick={() => start(check)}
                      >
                        {check.status === "missing" ? "Fix" : "Change"}
                      </Button>
                    )}
                  </>
                )}
              </li>
            );
          })}
      </ul>
      <datalist id={TAKES_LIST}>
        {takes.map((take) => (
          <option key={take} value={take} />
        ))}
      </datalist>
    </div>
  );
}
