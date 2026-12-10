import clsx from "clsx";
import {
  Clapperboard,
  Database,
  FlaskConical,
  FolderOpen,
  ListChecks,
  type LucideIcon,
  RotateCcw,
  Rows3,
  Workflow,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";

import { useDataset, useJobs, useResetDemo, useTimeline } from "@/api/queries";
import { type ConnectionState, useLiveEvents } from "@/api/useLiveEvents";
import { Button } from "@/components/ui";
import { ImportDialog } from "@/features/import/ImportDialog";

import styles from "./AppShell.module.css";
import { showTrainingData } from "./featureFlags";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  count?: number;
}

const CONNECTION_LABEL: Record<ConnectionState, string> = {
  connecting: "Connecting",
  live: "Live",
  offline: "Reconnecting",
};

export function AppShell() {
  const connection = useLiveEvents();
  const { data: timeline } = useTimeline();
  const { data: jobs = [] } = useJobs();
  const { data: dataset } = useDataset(showTrainingData);
  const reset = useResetDemo();
  const [importing, setImporting] = useState(false);

  const activeCount = jobs.filter(
    (job) => job.status === "queued" || job.status === "running",
  ).length;
  const reviewCount = jobs.filter(
    (job) => job.status === "awaiting_review",
  ).length;
  const gateCount = dataset?.pairs.filter(
    (pair) => pair.status === "awaiting_gate",
  ).length;

  const navItems: NavItem[] = [
    { to: "/timeline", label: "Timeline", icon: Rows3 },
    { to: "/jobs", label: "Jobs", icon: Workflow, count: activeCount },
    { to: "/review", label: "Review", icon: ListChecks, count: reviewCount },
    ...(showTrainingData
      ? [
          {
            to: "/dataset",
            label: "Training data",
            icon: Database,
            count: gateCount,
          },
        ]
      : []),
    { to: "/pipeline", label: "Pipeline", icon: FlaskConical },
  ];

  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <div className={styles.brand}>
          <Clapperboard size={18} />
          <span>VP Pipeline Studio</span>
        </div>
        <nav className={styles.nav} aria-label="Main">
          {navItems.map(({ to, label, icon: Icon, count }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                clsx(styles.navLink, isActive && styles.navLinkActive)
              }
            >
              <Icon size={16} />
              <span>{label}</span>
              {count ? <span className={styles.navCount}>{count}</span> : null}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className={styles.main}>
        <header className={styles.topbar}>
          <div className={styles.project}>
            <span className={styles.projectLabel}>Project</span>
            <span className={styles.projectName}>
              {timeline?.name ?? "Loading"}
            </span>
          </div>
          <div className={styles.topbarRight}>
            <span className={clsx(styles.connection, styles[connection])}>
              {CONNECTION_LABEL[connection]}
            </span>
            {timeline?.source !== "resolve" && (
              <Button
                size="small"
                onClick={() => setImporting(true)}
                title="Read shots from a folder on disk instead of the demo timeline"
                aria-label="Open shot folder"
              >
                <FolderOpen size={13} />{" "}
                <span className={styles.buttonText}>Open shot folder</span>
              </Button>
            )}
            <Button
              size="small"
              onClick={() => reset.mutate()}
              disabled={reset.isPending}
              title="Undo all changes: clear jobs, marks and results, and start again from the shots as first opened"
              aria-label="Reset changes"
            >
              <RotateCcw size={13} />{" "}
              <span className={styles.buttonText}>Reset changes</span>
            </Button>
          </div>
        </header>
        <main className={styles.content}>
          <Outlet />
        </main>
        {importing && <ImportDialog onClose={() => setImporting(false)} />}
      </div>
    </div>
  );
}
