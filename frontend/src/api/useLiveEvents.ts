/** Subscribes to the server's event stream and writes every update into the query cache. */

import { type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { toast } from "@/lib/toastStore";

import { EVENTS_URL } from "./client";
import { queryKeys } from "./queries";
import type { Job, Timeline, Worker } from "./types";

export type ConnectionState = "connecting" | "live" | "offline";

const RECONNECT_MS = 2000;
// The server sends a "ping" every 5 seconds. Three missed in a row means the stream is dead,
// even if the connection still looks open (a proxy can hold it after the server restarts).
const SILENCE_MS = 16000;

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
  if (job.status === "keyframe_review")
    toast.info(`${shot}: the keyframe is ready. Have a look at it.`);
  if (job.status === "awaiting_review")
    toast.success(`${shot} is on V2 and ready for review.`);
  if (job.status === "failed")
    toast.error(`${shot} failed: ${job.error ?? "unknown error"}`);
}

export function useLiveEvents(): ConnectionState {
  const queryClient = useQueryClient();
  const [state, setState] = useState<ConnectionState>("connecting");

  useEffect(() => {
    let source: EventSource | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let silence: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;
    const parse = <T>(event: MessageEvent<string>): T =>
      JSON.parse(event.data) as T;

    const reconnect = () => {
      source?.close();
      clearTimeout(silence);
      clearTimeout(retry);
      if (!stopped) retry = setTimeout(connect, RECONNECT_MS);
    };
    const heard = () => {
      clearTimeout(silence);
      silence = setTimeout(() => {
        setState("offline");
        reconnect();
      }, SILENCE_MS);
    };

    const connect = () => {
      const stream = new EventSource(EVENTS_URL);
      source = stream;
      heard();
      stream.addEventListener("ping", heard);
      // Anything the server sends shows it is there, not only its heartbeat. During a
      // job the updates come without a pause.
      for (const type of [
        "job.updated",
        "timeline.updated",
        "workers.updated",
        "reset",
      ])
        stream.addEventListener(type, heard);

      stream.onopen = () => {
        heard();
        setState("live");
        // Anything missed while disconnected is recovered by a refetch.
        void queryClient.invalidateQueries();
      };
      stream.onerror = () => {
        setState("offline");
        // The browser retries by itself after a dropped connection, but gives up for good
        // when the server answers with an error (as it does while it restarts). Then a
        // new stream is opened here, so the screen never stays cut off.
        if (stream.readyState === EventSource.CLOSED) reconnect();
      };

      stream.addEventListener("job.updated", (event) =>
        upsertJob(queryClient, parse<Job>(event)),
      );
      stream.addEventListener("timeline.updated", (event) => {
        queryClient.setQueryData(queryKeys.timeline, parse<Timeline>(event));
        void queryClient.invalidateQueries({ queryKey: queryKeys.preflight });
      });
      stream.addEventListener("workers.updated", (event) =>
        queryClient.setQueryData(
          queryKeys.workers,
          parse<{ workers: Worker[] }>(event).workers,
        ),
      );
      stream.addEventListener(
        "reset",
        () => void queryClient.invalidateQueries(),
      );
    };

    connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      clearTimeout(silence);
      source?.close();
    };
  }, [queryClient]);

  return state;
}
