import clsx from "clsx";
import { type CSSProperties, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { isPresenting } from "@/app/presentation";
import { useJobs, useMetrics, useStages, useWorkers } from "@/api/queries";
import type { Attention, Job, Metrics, Worker } from "@/api/types";
import { EmptyState, Panel, ProgressBar, StatusBadge } from "@/components/ui";
import { formatDuration, formatPercent, secondsBetween } from "@/lib/format";
import { ATTENTION, isActive, JOB_STATUS, jobProgress } from "@/lib/status";

import { JobDetail } from "./JobDetail";
import styles from "./jobs.module.css";

const CLOCK_TICK_MS = 500;

/** A clock that ticks only while something is running, so elapsed times stay live. */
function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), CLOCK_TICK_MS);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

interface Tile {
  label: string;
  value: string;
  hint?: string;
  color?: string;
  /** An invented figure: left out in presentation mode. */
  invented?: boolean;
}

const DASH = "–";

/** The five states Whisper's document asks the dashboard to show. */
const DASHBOARD_STATES: Attention[] = [
  "in_progress",
  "stalled",
  "creative_decision",
  "technical_decision",
  "broken",
  "outlier",
];

function dashboardTiles(metrics: Metrics | undefined): Tile[] {
  return DASHBOARD_STATES.map((state) => ({
    label: ATTENTION[state].label,
    value: String(metrics?.attention[state] ?? DASH),
    color: ATTENTION[state].color,
  }));
}

/** Whisper's success criteria, plus latency and cost per shot. */
function successTiles(metrics: Metrics | undefined): Tile[] {
  const rate = metrics?.first_pass_acceptance_rate;
  const turnaround = metrics?.average_turnaround_seconds;
  const quality = metrics?.average_quality_score;
  const gpuMinutes = metrics?.estimated_gpu_minutes_per_shot;
  const cost = metrics?.estimated_cost_per_shot_usd;
  const tiles: Tile[] = [
    {
      label: "First-pass acceptance",
      value: rate != null ? formatPercent(rate) : DASH,
    },
    {
      label: "Turnaround per shot",
      value: turnaround != null ? formatDuration(turnaround) : DASH,
      hint: "Simulated",
      invented: true,
    },
    {
      label: "Quality score",
      value: quality != null ? quality.toFixed(3) : DASH,
      hint: "Lower is closer",
      invented: true,
    },
    {
      label: "GPU time per shot",
      value: gpuMinutes != null ? `${gpuMinutes} min` : DASH,
      hint: "Rembrand-reported",
    },
    {
      label: "Cost per shot",
      value: cost != null ? `$${cost.toFixed(2)}` : DASH,
      hint: cost != null ? "Estimate" : "No GPU price set",
    },
  ];
  return isPresenting() ? tiles.filter((tile) => !tile.invented) : tiles;
}

function TileGroup({ title, tiles }: { title: string; tiles: Tile[] }) {
  return (
    <section className={styles.tileGroup}>
      <h2>{title}</h2>
      <ul className={styles.tiles}>
        {tiles.map((tile) => (
          <li
            key={tile.label}
            className={styles.tile}
            style={{ "--tone": tile.color } as CSSProperties}
          >
            <span className={styles.tileLabel}>{tile.label}</span>
            <span className={styles.tileValue}>{tile.value}</span>
            {tile.hint && <span className={styles.tileHint}>{tile.hint}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}

function WorkerList({ workers, jobs }: { workers: Worker[]; jobs: Job[] }) {
  return (
    <ul className={styles.workers}>
      {workers.map((worker) => {
        const job = jobs.find((candidate) => candidate.id === worker.job_id);
        return (
          <li
            key={worker.id}
            className={clsx(
              styles.worker,
              worker.status === "busy" && styles.busy,
            )}
          >
            <span className={styles.workerName}>{worker.name}</span>
            <span className={styles.muted}>{worker.gpu}</span>
            <span className={styles.workerJob}>
              {job ? job.clip_name : "Idle"}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

interface JobTableProps {
  jobs: Job[];
  selectedId: string | undefined;
  now: number;
  onSelect: (jobId: string) => void;
}

function JobTable({ jobs, selectedId, now, onSelect }: JobTableProps) {
  return (
    <table className={clsx(styles.table, styles.jobTable)}>
      <thead>
        <tr>
          <th>Shot</th>
          <th>Status</th>
          <th>Dashboard</th>
          <th>Progress</th>
          <th>Time</th>
        </tr>
      </thead>
      <tbody>
        {jobs.map((job) => (
          <tr
            key={job.id}
            className={clsx(
              styles.clickable,
              job.id === selectedId && styles.selected,
            )}
            onClick={() => onSelect(job.id)}
          >
            <td>
              <button
                className={styles.rowButton}
                onClick={() => onSelect(job.id)}
              >
                <span className="mono">{job.clip_name}</span>{" "}
                <span className={styles.muted}>
                  v{String(job.version).padStart(2, "0")}
                </span>
              </button>
            </td>
            <td>
              <StatusBadge
                status={JOB_STATUS[job.status]}
                pulsing={isActive(job)}
              />
            </td>
            <td>
              {job.attention === "none" ? (
                <span className={styles.muted}>{DASH}</span>
              ) : (
                <StatusBadge status={ATTENTION[job.attention]} />
              )}
            </td>
            <td className={styles.progressCell}>
              <ProgressBar
                value={jobProgress(job)}
                color={JOB_STATUS[job.status].color}
              />
            </td>
            <td className="mono">
              {job.started_at
                ? formatDuration(
                    secondsBetween(job.started_at, job.finished_at, now),
                  )
                : DASH}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The operator's screen: queue, workers and the detail of one job. */
export function JobsPage() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const { data: jobs = [] } = useJobs();
  const { data: workers = [] } = useWorkers();
  const { data: definitions = [] } = useStages();
  const { data: metrics } = useMetrics();
  const now = useNow(jobs.some(isActive));

  const selected = jobs.find((job) => job.id === jobId) ?? jobs[0];

  return (
    <div className={styles.page}>
      <div className={styles.summary}>
        <TileGroup title="Dashboard" tiles={dashboardTiles(metrics)} />
        <TileGroup title="Success criteria" tiles={successTiles(metrics)} />
      </div>

      <div className={styles.columns}>
        <div className={styles.left}>
          <Panel title="Workers">
            <WorkerList workers={workers} jobs={jobs} />
          </Panel>
          <Panel title="Jobs" flush className={styles.grow}>
            {jobs.length === 0 ? (
              <EmptyState
                title="No jobs yet"
                hint="Mark shots on the Timeline and send them to the pipeline."
              />
            ) : (
              <JobTable
                jobs={jobs}
                selectedId={selected?.id}
                now={now}
                onSelect={(id) => navigate(`/jobs/${id}`)}
              />
            )}
          </Panel>
        </div>

        {selected ? (
          <JobDetail
            job={selected}
            definitions={definitions}
            workers={workers}
            now={now}
          />
        ) : (
          <Panel title="Job detail">
            <EmptyState
              title="Select a job"
              hint="Its stages, checks and log appear here."
            />
          </Panel>
        )}
      </div>
    </div>
  );
}
