import { Sparkles } from "lucide-react";

import { useRelightForeground } from "@/api/queries";
import type { Job } from "@/api/types";
import { Button } from "@/components/ui";

/** True when a result is waiting for review and its foreground was not relit yet. */
export function canRelight(job: Job): boolean {
  return (
    job.status === "awaiting_review" &&
    job.stages.find((stage) => stage.key === "relight_foreground")?.status !==
      "passed"
  );
}

/**
 * Step 3, optional: the background is good but the actors do not sit in it. The
 * foreground is relit and the new composite replaces this one on V2.
 */
export function RelightButton({
  job,
  size,
}: {
  job: Job;
  size?: "medium" | "small";
}) {
  const relight = useRelightForeground();
  if (!canRelight(job)) return null;
  return (
    <Button
      size={size}
      onClick={() => relight.mutate(job.id)}
      disabled={relight.isPending}
      title={
        relight.error?.message ??
        "The background is good but the actors do not sit in it: relight them to match. The new composite replaces this one on V2."
      }
    >
      <Sparkles size={size === "small" ? 12 : 14} /> Relight the foreground
    </Button>
  );
}
