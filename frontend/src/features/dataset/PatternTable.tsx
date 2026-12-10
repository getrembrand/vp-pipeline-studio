import type { LightPattern } from "@/api/types";
import { StatusBadge } from "@/components/ui";

import styles from "./dataset.module.css";
import { CLOUD_COVER, formatStops } from "./labels";

const RELIABLE = { label: "Pattern found", color: "var(--state-approved)" };
const NOT_YET = { label: "No pattern yet", color: "var(--state-untouched)" };

/** What the accepted pairs say about the light ratio, per kind of sky. */
export function PatternTable({ patterns }: { patterns: LightPattern[] }) {
  return (
    <table className={styles.table}>
      <thead>
        <tr>
          <th>Sky</th>
          <th>Accepted pairs</th>
          <th>Mean ratio</th>
          <th>Spread</th>
          <th>Result</th>
        </tr>
      </thead>
      <tbody>
        {patterns.map((pattern) => (
          <tr key={pattern.cloud_cover}>
            <td>{CLOUD_COVER[pattern.cloud_cover]}</td>
            <td className="mono">{pattern.accepted_pairs}</td>
            <td className="mono">
              {pattern.mean_ratio_stops == null
                ? "–"
                : formatStops(pattern.mean_ratio_stops)}
            </td>
            <td className="mono">
              {pattern.spread_stops == null
                ? "–"
                : formatStops(pattern.spread_stops)}
            </td>
            <td>
              <StatusBadge status={pattern.reliable ? RELIABLE : NOT_YET} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
