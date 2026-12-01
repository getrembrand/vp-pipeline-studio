import { MutationCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Toaster } from "@/components/ui";
import { DatasetPage } from "@/features/dataset/DatasetPage";
import { JobsPage } from "@/features/jobs/JobsPage";
import { PipelinePage } from "@/features/pipeline/PipelinePage";
import { ReviewPage } from "@/features/review/ReviewPage";
import { TimelinePage } from "@/features/timeline/TimelinePage";
import { toast } from "@/lib/toastStore";

import { AppShell } from "./AppShell";

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } },
  // Every failed action is reported the same way, so screens need no error plumbing.
  mutationCache: new MutationCache({
    onError: (error) => toast.error(error instanceof Error ? error.message : "Request failed"),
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
