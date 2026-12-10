import clsx from "clsx";

import type { TrainingPair } from "@/api/types";
import { StatusBadge } from "@/components/ui";
import { PAIR_STATUS } from "@/lib/status";

import styles from "./dataset.module.css";
import { CLOUD_COVER, FOOTAGE_SOURCE, formatStops } from "./labels";

interface PairTableProps {
  pairs: TrainingPair[];
  selectedId: string | undefined;
  onSelect: (pairId: string) => void;
}

export function PairTable({ pairs, selectedId, onSelect }: PairTableProps) {
  return (
    <table className={styles.table}>
      <thead>
        <tr>
          <th>Shot</th>
          <th>Source</th>
          <th>Sky</th>
          <th>Light ratio</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        {pairs.map((pair) => (
          <tr
            key={pair.id}
            className={clsx(
              styles.clickable,
              pair.id === selectedId && styles.selected,
            )}
            onClick={() => onSelect(pair.id)}
          >
            <td>
              <button
                className={styles.rowButton}
                onClick={() => onSelect(pair.id)}
              >
                <span className="mono">{pair.shot_name}</span>
              </button>
              <span className={styles.subtle}>{pair.set_name}</span>
            </td>
            <td>{FOOTAGE_SOURCE[pair.source]}</td>
            <td>{CLOUD_COVER[pair.lighting.cloud_cover]}</td>
            <td className="mono">{formatStops(pair.lighting.ratio_stops)}</td>
            <td>
              <StatusBadge status={PAIR_STATUS[pair.status]} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
