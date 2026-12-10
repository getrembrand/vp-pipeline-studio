import { Check, Undo2 } from "lucide-react";
import { useState } from "react";

import { useReviewJob } from "@/api/queries";
import type { Job } from "@/api/types";
import { Button } from "@/components/ui";
import { RelightButton } from "@/features/steps/RelightButton";
import { toast } from "@/lib/toastStore";

import styles from "./review.module.css";

/** The human gate: nothing is final until a person approves it. */
export function ReviewForm({ job }: { job: Job }) {
  const review = useReviewJob();
  const [note, setNote] = useState("");
  const trimmed = note.trim();

  const approve = () =>
    review.mutate(
      { jobId: job.id, decision: "approve", note: trimmed || undefined },
      { onSuccess: () => toast.success(`${job.clip_name} approved.`) },
    );

  const reject = () =>
    review.mutate(
      { jobId: job.id, decision: "reject", note: trimmed },
      {
        onSuccess: () =>
          toast.info(
            `${job.clip_name} sent back. The result was removed from V2.`,
          ),
      },
    );

  return (
    <form className={styles.form} onSubmit={(event) => event.preventDefault()}>
      <label className={styles.noteField}>
        <span>Note</span>
        <textarea
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="Required when sending back. For example: trees in the background are too bright."
          rows={3}
          maxLength={1000}
        />
      </label>
      <div className={styles.formActions}>
        <RelightButton job={job} />
        <div className={styles.decisions}>
          <Button
            variant="danger"
            onClick={reject}
            disabled={!trimmed || review.isPending}
            title={trimmed ? undefined : "Write a note first"}
          >
            <Undo2 size={14} /> Send back
          </Button>
          <Button
            variant="primary"
            onClick={approve}
            disabled={review.isPending}
          >
            <Check size={14} /> Approve
          </Button>
        </div>
      </div>
    </form>
  );
}
