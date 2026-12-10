import { Check, CircleDashed, Minus, Sparkles, X } from "lucide-react";

import type { InputCheck } from "@/api/types";

import styles from "./import.module.css";

const ICON = {
  ok: Check,
  missing: X,
  optional: CircleDashed,
  assumed: Minus,
} as const;
const WORD = {
  ok: "Found",
  missing: "Missing",
  optional: "Optional, not given",
  assumed: "Demo data, not checked",
} as const;

/** One pre-flight result as a small icon; the detail is in the tooltip. */
export function CheckMark({ check }: { check: InputCheck }) {
  // The keyframe is the one optional input that is made for the user when it is absent.
  const made = check.key === "keyframe" && check.status === "optional";
  const Icon = made ? Sparkles : ICON[check.status];
  const text = `${check.label}: ${WORD[check.status]}. ${check.detail}`;
  return (
    <span className={styles[check.status]} title={text}>
      <Icon size={14} aria-label={text} />
    </span>
  );
}
