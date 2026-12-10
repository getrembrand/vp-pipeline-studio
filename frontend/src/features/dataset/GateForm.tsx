import { Check, Undo2 } from "lucide-react";
import { useState } from "react";

import { useReviewPair } from "@/api/queries";
import type { TrainingPair } from "@/api/types";
import { Button } from "@/components/ui";
import { toast } from "@/lib/toastStore";

import styles from "./dataset.module.css";

/** The human gate: no pair goes into training until a person accepts it. */
export function GateForm({ pair }: { pair: TrainingPair }) {
  const review = useReviewPair();
  const [note, setNote] = useState("");
  const trimmed = note.trim();

  const accept = () =>
    review.mutate(
      { pairId: pair.id, decision: "approve", note: trimmed || undefined },
      {
        onSuccess: () =>
          toast.success(`${pair.shot_name} accepted into the training set.`),
      },
    );

  const reject = () =>
    review.mutate(
      { pairId: pair.id, decision: "reject", note: trimmed },
      {
        onSuccess: () => toast.info(`${pair.shot_name} sent back for tuning.`),
      },
    );

  return (
    <form className={styles.form} onSubmit={(event) => event.preventDefault()}>
      <label className={styles.noteField}>
        <span>Note</span>
        <textarea
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="Required when sending back. For example: shadows are too hard."
          rows={3}
          maxLength={1000}
        />
      </label>
      <div className={styles.formActions}>
        <Button
          variant="danger"
          onClick={reject}
          disabled={!trimmed || review.isPending}
          title={trimmed ? undefined : "Write a note first"}
        >
          <Undo2 size={14} /> Send back
        </Button>
        <Button variant="primary" onClick={accept} disabled={review.isPending}>
          <Check size={14} /> Accept pair
        </Button>
      </div>
    </form>
  );
}
