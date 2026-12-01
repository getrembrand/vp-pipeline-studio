/** Small presentational building blocks shared by every screen. */

import clsx from "clsx";
import { X } from "lucide-react";
import {
  type ButtonHTMLAttributes,
  type CSSProperties,
  type ReactNode,
  useSyncExternalStore,
} from "react";

import type { Evidence } from "@/api/types";
import { EVIDENCE, type StatusStyle } from "@/lib/status";
import { toastStore, type ToastTone } from "@/lib/toastStore";

import styles from "./ui.module.css";

/** Sets the `--tone` custom property that badges, bars and toasts colour themselves with. */
const tone = (color: string) => ({ "--tone": color }) as CSSProperties;

// ------------------------------------------------------------------------- Button

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "primary" | "danger" | "ghost";
  size?: "medium" | "small";
  block?: boolean;
}

export function Button({
  variant = "default",
  size = "medium",
  block = false,
  className,
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={clsx(
        styles.button,
        variant !== "default" && styles[variant],
        size === "small" && styles.small,
        block && styles.block,
        className,
      )}
      {...rest}
    />
  );
}

// -------------------------------------------------------------------------- Badge

export function StatusBadge({ status, pulsing }: { status: StatusStyle; pulsing?: boolean }) {
  return (
    <span className={clsx(styles.badge, pulsing && styles.pulsing)} style={tone(status.color)}>
      {status.label}
    </span>
  );
}

export function EvidenceBadge({ evidence }: { evidence: Evidence }) {
  const style = EVIDENCE[evidence];
  return (
    <span className={styles.badge} style={tone(style.color)} title={style.meaning}>
      {style.label}
    </span>
  );
}

// ------------------------------------------------------------------- Progress bar

export function ProgressBar({ value, color }: { value: number; color?: string }) {
  const percent = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div
      className={styles.progress}
      style={color ? tone(color) : undefined}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
    >
      <div className={styles.progressFill} style={{ width: `${percent}%` }} />
    </div>
  );
}

// -------------------------------------------------------------------------- Panel

interface PanelProps {
  title?: ReactNode;
  actions?: ReactNode;
  flush?: boolean;
  className?: string;
  children: ReactNode;
}

export function Panel({ title, actions, flush, className, children }: PanelProps) {
  return (
    <section className={clsx(styles.panel, className)}>
      {(title || actions) && (
        <header className={styles.panelHeader}>
          {typeof title === "string" ? <h3>{title}</h3> : title}
          {actions}
        </header>
      )}
      <div className={clsx(styles.panelBody, flush && styles.flush)}>{children}</div>
    </section>
  );
}

// -------------------------------------------------------------------- Empty state

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className={styles.empty}>
      <p className={styles.emptyTitle}>{title}</p>
      {hint && <p className={styles.emptyHint}>{hint}</p>}
    </div>
  );
}

// ---------------------------------------------------------------- Definition list

export function Details({ items }: { items: Array<[label: string, value: ReactNode]> }) {
  return (
    <dl className={styles.details}>
      {items.map(([label, value]) => (
        <div key={label} style={{ display: "contents" }}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// ------------------------------------------------------------------------- Toasts

const TOAST_COLOR: Record<ToastTone, string> = {
  info: "var(--accent)",
  success: "var(--state-approved)",
  error: "var(--state-failed)",
};

export function Toaster() {
  const toasts = useSyncExternalStore(toastStore.subscribe, toastStore.getSnapshot);
  return (
    <div className={styles.toaster} aria-live="polite">
      {toasts.map((item) => (
        <div key={item.id} className={styles.toast} style={tone(TOAST_COLOR[item.tone])}>
          <span className={styles.toastMessage}>{item.message}</span>
          <button
            className={styles.toastClose}
            onClick={() => toastStore.dismiss(item.id)}
            aria-label="Dismiss"
          >
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
