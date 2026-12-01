/** One function per backend endpoint. */

import { http } from "./client";
import type {
  Clip,
  ClipInputs,
  ClipPreflight,
  DatasetOverview,
  Job,
  Metrics,
  PackagePreview,
  ReviewRequest,
  StageDefinition,
  SubmitJobsRequest,
  SystemInfo,
  Timeline,
  TrainingPair,
  TunePairRequest,
  Worker,
} from "./types";

export const api = {
  getSystem: () => http.get<SystemInfo>("/system"),
  getStages: () => http.get<StageDefinition[]>("/pipeline/stages"),
  getWorkers: () => http.get<Worker[]>("/workers"),
  getMetrics: () => http.get<Metrics>("/metrics"),
  resetDemo: () => http.post<void>("/reset"),

  getTimeline: () => http.get<Timeline>("/timeline"),
  markClip: (clipId: string, marked: boolean) =>
    http.post<Clip>(`/timeline/clips/${clipId}/mark`, { marked }),
  getPreflight: () => http.get<ClipPreflight[]>("/timeline/preflight"),
  setClipInputs: (clipId: string, body: ClipInputs) =>
    http.patch<ClipPreflight>(`/timeline/clips/${clipId}/inputs`, body),
  /** `frameIndex` counts from 0. Without it, the backend reads it from the file name. */
  importKeyframe: (clipId: string, file: File, frameIndex?: number) => {
    const query = new URLSearchParams({ filename: file.name });
    if (frameIndex !== undefined) query.set("frame_index", String(frameIndex));
    return http.putFile<ClipPreflight>(
      `/timeline/clips/${clipId}/keyframe?${query}`,
      file,
    );
  },
  removeKeyframe: (clipId: string) =>
    http.delete<ClipPreflight>(`/timeline/clips/${clipId}/keyframe`),

  getSampleFolder: () => http.get<{ path: string | null }>("/package/sample"),
  getKnownTakes: () => http.get<string[]>("/package/takes"),
  inspectFolder: (path: string) =>
    http.post<PackagePreview>("/package/inspect", { path }),
  loadFolder: (path: string) =>
    http.post<PackagePreview>("/package/load", { path }),

  getJobs: () => http.get<Job[]>("/jobs"),
  submitJobs: (body: SubmitJobsRequest) => http.post<Job[]>("/jobs", body),
  cancelJob: (jobId: string) => http.post<Job>(`/jobs/${jobId}/cancel`),
  retryJob: (jobId: string) => http.post<Job>(`/jobs/${jobId}/retry`),
  restoreJob: (jobId: string) => http.post<Job>(`/jobs/${jobId}/restore`, {}),
  reviewJob: (jobId: string, body: ReviewRequest) =>
    http.post<Job>(`/jobs/${jobId}/review`, body),

  getDataset: () => http.get<DatasetOverview>("/dataset"),
  tunePair: (pairId: string, body: TunePairRequest) =>
    http.patch<TrainingPair>(`/dataset/pairs/${pairId}`, body),
  applyPattern: (pairId: string) =>
    http.post<TrainingPair>(`/dataset/pairs/${pairId}/apply-pattern`),
  submitPair: (pairId: string) =>
    http.post<TrainingPair>(`/dataset/pairs/${pairId}/submit`),
  reviewPair: (pairId: string, body: ReviewRequest) =>
    http.post<TrainingPair>(`/dataset/pairs/${pairId}/review`, body),
};
