import { Check, X } from "lucide-react";

import type { QcCheck } from "@/api/types";

import styles from "./jobs.module.css";

/** Delivery checks: the result must line up with the original exactly. */
export function QcTable({ checks }: { checks: QcCheck[] }) {
  if (checks.length === 0) {
    return (
      <p className={styles.muted}>
        Checks run after the model returns its output.
      </p>
    );
  }
  return (
    <table className={`${styles.table} ${styles.qcTable}`}>
      <thead>
        <tr>
          <th>Check</th>
          <th>Original</th>
          <th>Result</th>
          <th aria-label="Passed" />
        </tr>
      </thead>
      <tbody>
        {checks.map((check) => (
          <tr key={check.key}>
            <td>{check.label}</td>
            <td className="mono">{check.expected}</td>
            <td className="mono">{check.actual}</td>
            <td className={check.passed ? styles.pass : styles.fail}>
              {check.passed ? (
                <Check size={14} aria-label="Passed" />
              ) : (
                <X size={14} aria-label="Failed" />
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
