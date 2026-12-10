import type { LightPattern, PairBrightness, TrainingPair } from "@/api/types";
import { ScenePreview } from "@/components/ScenePreview/ScenePreview";
import { Details, Panel, StatusBadge } from "@/components/ui";
import { PAIR_STATUS } from "@/lib/status";

import styles from "./dataset.module.css";
import { GateForm } from "./GateForm";
import { ATMOSPHERE, CLOUD_COVER, FOOTAGE_SOURCE, formatStops } from "./labels";
import { TuningForm } from "./TuningForm";

interface PairDetailProps {
  pair: TrainingPair;
  pattern: LightPattern | undefined;
}

function Decision({ pair, pattern }: PairDetailProps) {
  if (pair.status === "awaiting_gate")
    return <GateForm key={pair.id} pair={pair} />;
  if (pair.status === "accepted") {
    return (
      <p className={styles.hint}>
        Accepted by {pair.review?.reviewer}. The pair is locked.
      </p>
    );
  }
  return (
    <>
      {pair.review?.note && (
        <p className={styles.note}>
          Sent back by {pair.review.reviewer}: {pair.review.note}
        </p>
      )}
      {/* The key resets the form when the saved values change, for example after "Use pattern". */}
      <TuningForm
        key={`${pair.id}:${pair.lighting.ratio_stops}:${pair.materials_checked}`}
        pair={pair}
        pattern={pattern}
      />
    </>
  );
}

function percentBrighter(percent: number): string {
  if (percent === 0) return "Same brightness as Lumen";
  return `${Math.abs(percent)} % ${percent > 0 ? "brighter" : "darker"} than Lumen`;
}

function brightnessRows(brightness: PairBrightness | null): [string, string][] {
  if (!brightness) return [];
  const rows: [string, string][] = [];
  if (brightness.before_tuning_pct != null) {
    rows.push([
      "Pathtrace before tuning",
      percentBrighter(brightness.before_tuning_pct),
    ]);
  }
  rows.push([
    "Pathtrace picture",
    percentBrighter(brightness.pathtrace_vs_lumen_pct),
  ]);
  rows.push(["Brightness figure", brightness.source]);
  return rows;
}

/** One pair: both renders, the light setup, and the step the pair is waiting for. */
export function PairDetail({ pair, pattern }: PairDetailProps) {
  const light = pair.lighting;
  return (
    <Panel
      title={
        <div className={styles.detailTitle}>
          <span className="mono">{pair.shot_name}</span>
          <span className={styles.subtle}>{pair.set_name}</span>
        </div>
      }
      actions={<StatusBadge status={PAIR_STATUS[pair.status]} />}
    >
      <div className={styles.detail}>
        <div className={styles.renders}>
          <figure>
            <ScenePreview
              scene={pair.scene}
              pass="lumen"
              src={pair.stills.lumen}
              className={styles.render}
            />
            <figcaption>Input: Lumen</figcaption>
          </figure>
          {pair.stills.pathtrace_before && (
            <figure>
              <ScenePreview
                scene={pair.scene}
                pass="keyframe"
                src={pair.stills.pathtrace_before}
                className={styles.render}
              />
              <figcaption>Pathtrace before tuning</figcaption>
            </figure>
          )}
          <figure>
            <ScenePreview
              scene={pair.scene}
              pass="keyframe"
              src={pair.stills.pathtrace}
              className={styles.render}
            />
            <figcaption>
              {pair.stills.pathtrace_before
                ? "Target: Pathtrace after tuning"
                : "Target: Pathtrace"}
            </figcaption>
          </figure>
        </div>
        <p className={styles.hint}>
          {pair.stills_source
            ? `Real stills from: ${pair.stills_source}. The light values below are demo data.`
            : "Illustrations, not renders. Light values are demo data."}
        </p>

        <Details
          items={[
            ["Source", FOOTAGE_SOURCE[pair.source]],
            [
              "Length",
              pair.frame_count === 1
                ? "1 frame (a still)"
                : `${pair.frame_count} frames`,
            ],
            ["Sun inclination", `${light.sun_inclination_deg}°`],
            [
              "Sky",
              `${CLOUD_COVER[light.cloud_cover]}, ${ATMOSPHERE[light.atmosphere]} air`,
            ],
            ["Ratio in Lumen", formatStops(light.lumen_ratio_stops)],
            ["Ratio in Pathtrace", formatStops(light.ratio_stops)],
            ...brightnessRows(pair.brightness),
          ]}
        />

        <section>
          <h3>
            {pair.status === "awaiting_gate" ? "Gate review" : "Light tuning"}
          </h3>
          <Decision pair={pair} pattern={pattern} />
        </section>
      </div>
    </Panel>
  );
}
