import { useState } from "react";

import { useJobs, usePreflight, useStages, useTimeline } from "@/api/queries";
import { EmptyState } from "@/components/ui";
import { latestJobForClip } from "@/lib/status";

import { Inspector } from "./Inspector";
import { SubmitPanel } from "./SubmitPanel";
import styles from "./timeline.module.css";
import { TimelineTracks } from "./TimelineTracks";
import { Viewer } from "./Viewer";

/** The producer's screen: watch the edit, mark shots, send them, see results land on V2. */
export function TimelinePage() {
  const { data: timeline, isLoading, isError } = useTimeline();
  const { data: jobs = [] } = useJobs();
  const { data: stages = [] } = useStages();
  const { data: preflight = [] } = usePreflight();
  const [selectedClipId, setSelectedClipId] = useState<string>();

  if (isLoading) return <EmptyState title="Loading timeline" />;
  if (isError || !timeline) {
    return (
      <EmptyState
        title="Cannot reach the backend"
        hint="Start the API server on port 8000, then reload this page."
      />
    );
  }

  const clip =
    timeline.clips.find((candidate) => candidate.id === selectedClipId) ??
    timeline.clips[0];
  const latestJob = clip && latestJobForClip(jobs, clip.id);
  const hasResult = timeline.results.some(
    (result) => result.clip_id === clip?.id,
  );
  const sendable = timeline.clips.filter(
    (candidate) =>
      candidate.status === "marked" || candidate.status === "rejected",
  );

  return (
    <div className={styles.page}>
      <Viewer
        clip={clip}
        fps={timeline.fps}
        hasResult={hasResult}
        latestJob={latestJob}
        stages={stages}
      />
      <div className={styles.side}>
        <Inspector
          clip={clip}
          fps={timeline.fps}
          latestJob={latestJob}
          preflight={preflight.find((item) => item.clip_id === clip?.id)}
          filesOnDisk={timeline.source !== "seed"}
        />
        <SubmitPanel sendable={sendable} preflight={preflight} />
      </div>
      <div className={styles.bottom}>
        <TimelineTracks
          timeline={timeline}
          selectedClipId={clip?.id}
          onSelect={setSelectedClipId}
        />
      </div>
    </div>
  );
}
