/** React Query hooks. Components use these and never call `api` directly. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { toast } from "@/lib/toastStore";

import { api } from "./endpoints";
import type {
  ClipInputs,
  Timeline,
  ReviewRequest,
  SubmitJobsRequest,
  TunePairRequest,
} from "./types";

export const queryKeys = {
  system: ["system"] as const,
  stages: ["stages"] as const,
  timeline: ["timeline"] as const,
  jobs: ["jobs"] as const,
  workers: ["workers"] as const,
  metrics: ["metrics"] as const,
  dataset: ["dataset"] as const,
  preflight: ["preflight"] as const,
  takes: ["takes"] as const,
  sampleFolder: ["sample-folder"] as const,
};

const STATIC = { staleTime: Infinity } as const;
const METRICS_REFRESH_MS = 3000;
const RESOLVE_REFRESH_MS = 3000;

export const useSystem = () =>
  useQuery({ queryKey: queryKeys.system, queryFn: api.getSystem, ...STATIC });

export const useStages = () =>
  useQuery({ queryKey: queryKeys.stages, queryFn: api.getStages, ...STATIC });

/** A real Resolve changes without telling the app, so its timeline is re-read regularly. */
export const useTimeline = () => {
  const { data: system } = useSystem();
  const resolveIsReal = system?.integrations.some(
    (integration) =>
      integration.name === "DaVinci Resolve" && !integration.simulated,
  );
  return useQuery({
    queryKey: queryKeys.timeline,
    queryFn: api.getTimeline,
    refetchInterval: resolveIsReal ? RESOLVE_REFRESH_MS : false,
  });
};

/** Re-read whenever the timeline changes (see useLiveEvents). */
export const usePreflight = () =>
  useQuery({ queryKey: queryKeys.preflight, queryFn: api.getPreflight });

export const useKnownTakes = () =>
  useQuery({ queryKey: queryKeys.takes, queryFn: api.getKnownTakes });

export const useSampleFolder = () =>
  useQuery({
    queryKey: queryKeys.sampleFolder,
    queryFn: api.getSampleFolder,
    ...STATIC,
  });

export const useSetClipInputs = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ clipId, ...body }: ClipInputs & { clipId: string }) =>
      api.setClipInputs(clipId, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.preflight });
      void queryClient.invalidateQueries({ queryKey: queryKeys.takes });
    },
  });
};

/** The timeline is re-read too: the clip carries the keyframe's frame and preview. */
const useKeyframeChange = <Input>(
  mutationFn: (input: Input) => Promise<unknown>,
) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.preflight });
      void queryClient.invalidateQueries({ queryKey: queryKeys.timeline });
    },
  });
};

export const useImportKeyframe = () =>
  useKeyframeChange(
    (input: { clipId: string; file: File; frameIndex?: number }) =>
      api.importKeyframe(input.clipId, input.file, input.frameIndex),
  );

export const useRemoveKeyframe = () => useKeyframeChange(api.removeKeyframe);

/** Choose, on the timeline, the frame a shot's keyframe is generated from. */
export const useChooseKeyframeFrame = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { clipId: string; frameIndex: number }) =>
      api.chooseKeyframeFrame(input.clipId, input.frameIndex),
    onSuccess: (clip) => {
      // Put the new frame on screen at once, then read the timeline again.
      queryClient.setQueryData<Timeline>(
        queryKeys.timeline,
        (timeline) =>
          timeline && {
            ...timeline,
            clips: timeline.clips.map((item) =>
              item.id === clip.id ? clip : item,
            ),
          },
      );
      void queryClient.invalidateQueries({ queryKey: queryKeys.timeline });
    },
    onError: (error: Error) => toast.error(error.message),
  });
};

export const useInspectFolder = () =>
  useMutation({ mutationFn: api.inspectFolder });

export const useLoadFolder = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.loadFolder,
    onSuccess: () => void queryClient.invalidateQueries(),
  });
};

export const useJobs = () =>
  useQuery({ queryKey: queryKeys.jobs, queryFn: api.getJobs });

export const useWorkers = () =>
  useQuery({ queryKey: queryKeys.workers, queryFn: api.getWorkers });

export const useMetrics = () =>
  useQuery({
    queryKey: queryKeys.metrics,
    queryFn: api.getMetrics,
    refetchInterval: METRICS_REFRESH_MS,
  });

// Mutations do not update the cache themselves: the server pushes every change
// over the event stream (see useLiveEvents), which keeps all open tabs consistent.

export const useMarkClip = () =>
  useMutation({
    mutationFn: ({ clipId, marked }: { clipId: string; marked: boolean }) =>
      api.markClip(clipId, marked),
  });

export const useSubmitJobs = () =>
  useMutation({
    mutationFn: (body: SubmitJobsRequest) => api.submitJobs(body),
    onSuccess: (jobs) =>
      toast.info(
        `${jobs.length} ${jobs.length === 1 ? "shot" : "shots"} sent to the pipeline.`,
      ),
  });

export const usePropagateJob = () =>
  useMutation({ mutationFn: api.propagateJob });

export const useReplaceJobKeyframe = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      jobId,
      file,
      frameIndex,
    }: {
      jobId: string;
      file: File;
      frameIndex?: number;
    }) => api.replaceJobKeyframe(jobId, file, frameIndex),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.preflight });
      void queryClient.invalidateQueries({ queryKey: queryKeys.timeline });
    },
  });
};

export const useRelightForeground = () =>
  useMutation({
    mutationFn: api.relightForeground,
    onSuccess: (job) =>
      toast.info(`Relighting the foreground of ${job.clip_name}.`),
  });

export const useCancelJob = () => useMutation({ mutationFn: api.cancelJob });

export const useRetryJob = () => useMutation({ mutationFn: api.retryJob });

export const useRestoreJob = () => useMutation({ mutationFn: api.restoreJob });

export const useReviewJob = () =>
  useMutation({
    mutationFn: ({ jobId, ...body }: ReviewRequest & { jobId: string }) =>
      api.reviewJob(jobId, body),
  });

// The training set has no live events: it only changes when this user acts on it.

export const useDataset = (enabled = true) =>
  useQuery({ queryKey: queryKeys.dataset, queryFn: api.getDataset, enabled });

function useDatasetMutation<TInput>(
  mutationFn: (input: TInput) => Promise<unknown>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: queryKeys.dataset }),
  });
}

export const useTunePair = () =>
  useDatasetMutation(
    ({ pairId, ...body }: TunePairRequest & { pairId: string }) =>
      api.tunePair(pairId, body),
  );

export const useApplyPattern = () => useDatasetMutation(api.applyPattern);

export const useSubmitPair = () => useDatasetMutation(api.submitPair);

export const useReviewPair = () =>
  useDatasetMutation(
    ({ pairId, ...body }: ReviewRequest & { pairId: string }) =>
      api.reviewPair(pairId, body),
  );

export const useResetDemo = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.resetDemo,
    onSuccess: () => {
      void queryClient.invalidateQueries();
      toast.info(
        "Changes reset. The shots are as they were when first opened.",
      );
    },
  });
};
