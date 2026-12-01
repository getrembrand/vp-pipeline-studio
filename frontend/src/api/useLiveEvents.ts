/** Subscribes to the server's event stream and writes every update into the query cache. */

import { type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { toast } from "@/lib/toastStore";

import { EVENTS_URL } from "./client";
import { queryKeys } from "./queries";
import type { Job, Timeline, Worker } from "./types";

export type ConnectionState = "connecting" | "live" | "offline";

function upsertJob(queryClient: QueryClient, job: Job): void {
  const previous = queryClient
    .getQueryData<Job[]>(queryKeys.jobs)
    ?.find((candidate) => candidate.id === job.id);

  queryClient.setQueryData<Job[]>(queryKeys.jobs, (jobs = []) =>
    previous
      ? jobs.map((candidate) => (candidate.id === job.id ? job : candidate))
      : [job, ...jobs],
  );

  if (previous?.status !== job.status) {
    announceTransition(job);
    void queryClient.invalidateQueries({ queryKey: queryKeys.metrics });
  }
}

function announceTransition(job: Job): void {
  const shot = `${job.clip_name} v${String(job.version).padStart(2, "0")}`;
  if (job.status === "awaiting_review")
    toast.success(`${shot} is on V2 and ready for review.`);
  if (job.status === "failed")
    toast.error(`${shot} failed: ${job.error ?? "unknown error"}`);
}

export function useLiveEvents(): ConnectionState {
  const queryClient = useQueryClient();
  const [state, setState] = useState<ConnectionState>("connecting");

  useEffect(() => {
    const source = new EventSource(EVENTS_URL);
    const parse = <T>(event: MessageEvent<string>): T =>
      JSON.parse(event.data) as T;

    source.onopen = () => {
      setState("live");
      // Anything missed while disconnected is recovered by a refetch.
      void queryClient.invalidateQueries();
    };
    source.onerror = () => setState("offline"); // EventSource reconnects by itself

    source.addEventListener("job.updated", (event) =>
      upsertJob(queryClient, parse<Job>(event)),
    );
    source.addEventListener("timeline.updated", (event) => {
      queryClient.setQueryData(queryKeys.timeline, parse<Timeline>(event));
      void queryClient.invalidateQueries({ queryKey: queryKeys.preflight });
    });
    source.addEventListener("workers.updated", (event) =>
      queryClient.setQueryData(
        queryKeys.workers,
        parse<{ workers: Worker[] }>(event).workers,
      ),
    );
    source.addEventListener(
      "reset",
      () => void queryClient.invalidateQueries(),
    );

    return () => source.close();
  }, [queryClient]);

  return state;
}
