/** Mirrors the backend's domain models. Keep in sync with `backend/src/vp_studio/domain`. */

export type ClipStatus =
  | "untouched"
  | "marked"
  | "queued"
  | "processing"
  | "in_review"
  | "approved"
  | "rejected";

export type JobStatus =
  | "queued"
  | "running"
  /** The keyframe is made; the job waits for a person to propagate or replace it. */
  | "keyframe_review"
  | "awaiting_review"
  | "approved"
  | "rejected"
  | "failed"
  | "cancelled"
  | "superseded";

export type StageKey =
  | "ingest"
  | "locate_layers"
  | "render_lumen"
  | "keyframe"
  | "propagate"
  | "relight_foreground"
  | "qc"
  | "recomposite"
  | "score"
  | "deliver";

export type StageStatus =
  "pending" | "running" | "passed" | "failed" | "skipped";
/** "image_lora" is TraceLift, the keyframe model; "path_traced" is the user's own still. */
export type KeyframeSource = "path_traced" | "image_lora";
export type FaultInjection =
  | "none"
  | "short_output"
  | "model_timeout"
  | "stall"
  | "poor_quality"
  | "wrong_format";
export type LightingMode = "keep" | "change";
export type TimeOfDay = "midday" | "golden_hour" | "sunset" | "dusk" | "night";
/** Dashboard states. The five named ones are the list in Whisper's document. */
export type Attention =
  | "none"
  | "in_progress"
  | "stalled"
  | "creative_decision"
  | "technical_decision"
  | "broken"
  | "outlier";
export type PairStatus =
  "needs_tuning" | "awaiting_gate" | "accepted" | "rejected";
export type CloudCover = "clear" | "partly_cloudy" | "overcast";
export type Atmosphere = "clear" | "hazy";
export type FootageSource = "ftv" | "mbi" | "test_shoot";
export type ReviewDecision = "approve" | "reject";
export type Evidence = "fact" | "reported" | "proposal" | "plan";
/** "none" is a shot without an illustrated preview, such as one read from a real Resolve. */
export type SceneKind =
  "villa_day" | "garden_day" | "chalet_dusk" | "street_night" | "none";

export interface Resolution {
  width: number;
  height: number;
}

export interface Clip {
  id: string;
  name: string;
  set_name: string;
  scene: SceneKind;
  camera: string;
  start_frame: number;
  frame_count: number;
  resolution: Resolution;
  colourspace: string;
  codec: string;
  bit_depth: number;
  source_path: string;
  unreal_take: string;
  /** Null means: next to the plate, by the app's naming rule. */
  matte_path: string | null;
  camera_track_path: string | null;
  /** A path-traced still of one frame, imported by the user. Null or empty: none given. */
  keyframe_path: string | null;
  /** Which frame of the shot the keyframe shows, counted from 0. */
  keyframe_frame: number;
  /** Set when a browser can show the keyframe file. */
  keyframe_url: string | null;
  /** The frame chosen on the timeline for the generated keyframe. Null: none chosen. */
  chosen_keyframe_frame: number | null;
  /** The frame the generated keyframe is made from, counted from 0. */
  generation_frame: number;
  /** Simulation only: a real file the stand-in model hands back as its output. */
  model_output_path: string | null;
  status: ClipStatus;
  note: string | null;
  /** Real frames of the shot from project documents, by view name. Empty for illustrated shots. */
  stills: Record<string, string>;
  stills_source: string | null;
  /** Playable clips of the shot, by view name. Empty for shots without any. */
  videos: Record<string, string>;
  videos_source: string | null;
  reported_quality: ReportedQuality | null;
}

/** Scores a project document already gives for a shot. The app did not measure them. */
export interface ReportedQuality {
  metric: string;
  source: string;
  lumen: number;
  by_keyframe: Record<KeyframeSource, number>;
}

export interface ResultClip {
  clip_id: string;
  job_id: string;
  version: number;
  start_frame: number;
  frame_count: number;
  path: string;
}

export interface Timeline {
  id: string;
  name: string;
  fps: number;
  clips: Clip[];
  results: ResultClip[];
  source: TimelineSource;
  /** The shot folder on disk, when the timeline was read from one. */
  package_root: string | null;
}

export type TimelineSource = "seed" | "package" | "resolve";
/** "assumed" is demo data: named, but nothing on disk to check. */
export type InputStatus = "ok" | "missing" | "optional" | "assumed";

export interface InputCheck {
  key:
    | "plate"
    | "matte"
    | "background"
    | "unreal_take"
    | "camera_track"
    | "keyframe"
    | "frame_range"
    | "format";
  label: string;
  status: InputStatus;
  detail: string;
}

/** Whether a shot has everything the pipeline needs before it can be sent. */
export interface ClipPreflight {
  clip_id: string;
  clip_name: string;
  checks: InputCheck[];
  ready: boolean;
}

export interface ClipInputs {
  unreal_take?: string;
  matte_path?: string;
  camera_track_path?: string;
}

/** What opening a shot folder would put on the timeline. */
export interface PackagePreview {
  path: string;
  name: string;
  fps: number;
  shots: ClipPreflight[];
  notes: string[];
}

/** One thing a stage worked with or made, for example "Keyframe: frame 63". */
export interface StageDetail {
  label: string;
  value: string;
}

export interface StageRun {
  key: StageKey;
  status: StageStatus;
  progress: number;
  message: string | null;
  details: StageDetail[];
  started_at: string | null;
  finished_at: string | null;
}

export interface QcCheck {
  key: string;
  label: string;
  expected: string;
  actual: string;
  passed: boolean;
}

export interface LogLine {
  at: string;
  stage: StageKey | null;
  message: string;
}

export interface Review {
  decision: ReviewDecision;
  reviewer: string;
  note: string | null;
  at: string;
}

export interface OutputSpec {
  path: string;
  start_frame: number;
  frame_count: number;
  fps: number;
  resolution: Resolution;
  colourspace: string;
  codec: string;
  bit_depth: number;
}

export interface JobOptions {
  keyframe_source: KeyframeSource;
  lighting: LightingMode;
  time_of_day: TimeOfDay | null;
  relight_foreground: boolean;
  fault: FaultInjection;
}

export interface QualityScore {
  metric: string;
  value: number; // lower is closer to the reference
  reference: string;
  /** The same metric for the untreated Lumen render. */
  baseline: number | null;
  /** False when the value comes from a project document. */
  simulated: boolean;
}

export interface Job {
  id: string;
  clip_id: string;
  clip_name: string;
  version: number;
  options: JobOptions;
  status: JobStatus;
  stages: StageRun[];
  worker_id: string | null;
  qc_checks: QcCheck[];
  /** The keyframe this job uses, once made, and a URL when a browser can show it. */
  keyframe: {
    path: string;
    frame_index: number;
    source: KeyframeSource;
    /** Measured: how long the keyframe model took. Null for a still the user gave. */
    generation_seconds: number | null;
  } | null;
  keyframe_url: string | null;
  output: OutputSpec | null;
  quality: QualityScore | null;
  attention: Attention;
  review: Review | null;
  error: string | null;
  logs: LogLine[];
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  /** True once this version was placed on V2. It can then be restored. */
  delivered: boolean;
}

export interface Worker {
  id: string;
  name: string;
  gpu: string;
  status: "idle" | "busy";
  job_id: string | null;
}

export interface StageDefinition {
  key: StageKey;
  title: string;
  description: string;
  system: string;
  evidence: Evidence;
  real_estimate: string;
  simulated_seconds: number;
  open_decision: string | null;
  /** What the stage is given and what it hands on, in plain words. */
  inputs: string[];
  outputs: string[];
}

export interface Metrics {
  shots_total: number;
  shots_marked: number;
  shots_approved: number;
  jobs_total: number;
  jobs_queued: number;
  jobs_running: number;
  jobs_awaiting_review: number;
  jobs_failed: number;
  workers_busy: number;
  workers_total: number;
  average_processing_seconds: number | null;
  approval_rate: number | null;
  first_pass_acceptance_rate: number | null;
  average_turnaround_seconds: number | null;
  average_quality_score: number | null;
  estimated_gpu_minutes_per_shot: number | null;
  estimated_cost_per_shot_usd: number | null;
  attention: Record<Attention, number>;
}

export interface Integration {
  name: string;
  role: string;
  adapter: string;
  simulated: boolean;
}

export interface SystemInfo {
  app_name: string;
  version: string;
  simulation_speed: number;
  /** A job waits for a person once its keyframe is made. */
  step_by_step: boolean;
  integrations: Integration[];
}

export interface SubmitJobsRequest extends JobOptions {
  clip_ids: string[];
}

export interface LightingSetup {
  sun_inclination_deg: number;
  cloud_cover: CloudCover;
  atmosphere: Atmosphere;
  luminance: number;
  lumen_ratio_stops: number;
  ratio_stops: number | null;
  skylight_intensity: number | null;
  directional_intensity: number | null;
}

export interface TrainingPair {
  id: string;
  shot_name: string;
  set_name: string;
  scene: SceneKind;
  source: FootageSource;
  frame_count: number;
  lumen_path: string;
  pathtrace_path: string;
  lighting: LightingSetup;
  materials_checked: boolean;
  ratio_from_pattern: boolean;
  status: PairStatus;
  review: Review | null;
  /** Real stills of the pair from project documents: lumen, pathtrace, pathtrace_before. */
  stills: Record<string, string>;
  stills_source: string | null;
  brightness: PairBrightness | null;
}

/** How much brighter the path-traced still is than the Lumen still, in percent. */
export interface PairBrightness {
  pathtrace_vs_lumen_pct: number;
  before_tuning_pct: number | null;
  source: string;
}

export interface LightPattern {
  cloud_cover: CloudCover;
  accepted_pairs: number;
  mean_ratio_stops: number | null;
  spread_stops: number | null;
  reliable: boolean;
}

export interface DatasetOverview {
  pairs: TrainingPair[];
  patterns: LightPattern[];
  accepted: number;
  target: number;
}

export interface TunePairRequest {
  ratio_stops?: number;
  materials_checked?: boolean;
}

export interface ReviewRequest {
  decision: ReviewDecision;
  reviewer?: string;
  note?: string;
}
