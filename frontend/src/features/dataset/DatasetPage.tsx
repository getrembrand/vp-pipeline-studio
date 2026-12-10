import { useNavigate, useParams } from "react-router-dom";

import { useDataset } from "@/api/queries";
import type { PairStatus, TrainingPair } from "@/api/types";
import { EmptyState, Panel, ProgressBar } from "@/components/ui";
import { PAIR_STATUS } from "@/lib/status";

import styles from "./dataset.module.css";
import { PairDetail } from "./PairDetail";
import { PairTable } from "./PairTable";
import { PatternTable } from "./PatternTable";

const STATUS_ORDER: PairStatus[] = [
  "awaiting_gate",
  "needs_tuning",
  "rejected",
  "accepted",
];

/** Pairs that need someone's attention come first. */
function byUrgency(pairs: TrainingPair[]): TrainingPair[] {
  return [...pairs].sort(
    (a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status),
  );
}

/**
 * Section 1 of Whisper's document: build the training set from Lumen and Pathtrace pairs,
 * re-tune the light for each one, and pass every pair through a human gate.
 */
export function DatasetPage() {
  const { pairId } = useParams();
  const navigate = useNavigate();
  const { data: dataset } = useDataset();

  if (!dataset) return <EmptyState title="Loading the training set" />;

  const pairs = byUrgency(dataset.pairs);
  const selected = pairs.find((pair) => pair.id === pairId) ?? pairs[0];
  const pattern = dataset.patterns.find(
    (candidate) => candidate.cloud_cover === selected?.lighting.cloud_cover,
  );
  const count = (status: PairStatus) =>
    pairs.filter((pair) => pair.status === status).length;

  return (
    <div className={styles.page}>
      <header className={styles.intro}>
        <h1>Training data</h1>
        <p>
          The model learns from pairs: a real-time Lumen background as the input
          and a Pathtrace render of the same frames as the target. Each pair is
          re-tuned by hand and passes a human gate before it goes into training.
        </p>
      </header>

      <ul className={styles.tiles}>
        <li className={styles.tile}>
          <span className={styles.tileLabel}>Accepted pairs</span>
          <span className={styles.tileValue}>
            {dataset.accepted} of {dataset.target}
          </span>
          <ProgressBar
            value={dataset.accepted / dataset.target}
            color="var(--state-approved)"
          />
        </li>
        {(["awaiting_gate", "needs_tuning", "rejected"] as const).map(
          (status) => (
            <li key={status} className={styles.tile}>
              <span className={styles.tileLabel}>
                {PAIR_STATUS[status].label}
              </span>
              <span className={styles.tileValue}>{count(status)}</span>
            </li>
          ),
        )}
      </ul>

      <div className={styles.columns}>
        <div className={styles.left}>
          <Panel title="Pairs" flush>
            <PairTable
              pairs={pairs}
              selectedId={selected?.id}
              onSelect={(id) => navigate(`/dataset/${id}`)}
            />
          </Panel>
          <Panel title="Is there a pattern in the light ratios?" flush>
            <PatternTable patterns={dataset.patterns} />
            <p className={styles.footnote}>
              A pattern needs three accepted pairs within half a stop. Once one
              exists, the ratio can be filled in automatically. Whether real
              scenes show a pattern is still open.
            </p>
          </Panel>
        </div>

        {selected && <PairDetail pair={selected} pattern={pattern} />}
      </div>
    </div>
  );
}
