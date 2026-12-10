import {
  MutationCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Toaster } from "@/components/ui";
import { DatasetPage } from "@/features/dataset/DatasetPage";
import { JobsPage } from "@/features/jobs/JobsPage";
import { PipelinePage } from "@/features/pipeline/PipelinePage";
import { ReviewPage } from "@/features/review/ReviewPage";
import { TimelinePage } from "@/features/timeline/TimelinePage";
import { toast } from "@/lib/toastStore";

import { queryKeys } from "@/api/queries";

import { AppShell } from "./AppShell";

/** What an action can change. Refetched after every action, whether or not it worked. */
const CHANGED_BY_ACTIONS = [
  queryKeys.timeline,
  queryKeys.jobs,
  queryKeys.preflight,
  queryKeys.workers,
];

const queryClient: QueryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } },
  mutationCache: new MutationCache({
    // Every failed action is reported the same way, so screens need no error plumbing.
    onError: (error) =>
      toast.error(error instanceof Error ? error.message : "Request failed"),
    // The screen must show the result of an action even when the live event stream is
    // down, and must catch up after a refusal that came from showing an old state.
    onSettled: () => {
      for (const queryKey of CHANGED_BY_ACTIONS)
        void queryClient.invalidateQueries({ queryKey });
    },
  }),
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<Navigate to="/timeline" replace />} />
            <Route path="timeline" element={<TimelinePage />} />
            <Route path="jobs/:jobId?" element={<JobsPage />} />
            <Route path="review/:jobId?" element={<ReviewPage />} />
            <Route path="dataset/:pairId?" element={<DatasetPage />} />
            <Route path="pipeline" element={<PipelinePage />} />
            <Route path="*" element={<Navigate to="/timeline" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster />
    </QueryClientProvider>
  );
}
