import { Save, Send, Wand2 } from "lucide-react";
import { useState } from "react";

import { useApplyPattern, useSubmitPair, useTunePair } from "@/api/queries";
import type { LightPattern, TrainingPair } from "@/api/types";
import { Button } from "@/components/ui";
import { toast } from "@/lib/toastStore";

import styles from "./dataset.module.css";
import { formatStops, MAX_RATIO_STOPS, splitLuminance } from "./labels";

interface TuningFormProps {
  pair: TrainingPair;
  pattern: LightPattern | undefined; // for this pair's kind of sky
}

/**
 * Re-tunes a scene for Pathtrace the way Whisper's document describes: keep the overall
 * luminance, and set the contrast ratio between the skylight and the directional light.
 */
export function TuningForm({ pair, pattern }: TuningFormProps) {
  const tune = useTunePair();
  const applyPattern = useApplyPattern();
  const submit = useSubmitPair();

  const saved = pair.lighting.ratio_stops;
  const [ratio, setRatio] = useState(saved ?? pair.lighting.lumen_ratio_stops);
  const [materialsChecked, setMaterialsChecked] = useState(
    pair.materials_checked,
  );

  const dirty = ratio !== saved || materialsChecked !== pair.materials_checked;
  const busy = tune.isPending || applyPattern.isPending || submit.isPending;
  const light = splitLuminance(pair.lighting.luminance, ratio);

  const save = () =>
    tune.mutate({
      pairId: pair.id,
      ratio_stops: ratio,
      materials_checked: materialsChecked,
    });

  const usePattern = () =>
    applyPattern.mutate(pair.id, {
      onSuccess: () => {
        if (pattern?.mean_ratio_stops != null)
          setRatio(pattern.mean_ratio_stops);
      },
    });

  const sendToGate = () =>
    submit.mutate(pair.id, {
      onSuccess: () => toast.info(`${pair.shot_name} is waiting at the gate.`),
    });

  return (
    <form className={styles.form} onSubmit={(event) => event.preventDefault()}>
      <label className={styles.sliderField}>
        <span>
          Directional light over skylight
          <strong className="mono">{formatStops(ratio)}</strong>
        </span>
        <input
          type="range"
          min={0}
          max={MAX_RATIO_STOPS}
          step={0.1}
          value={ratio}
          onChange={(event) => setRatio(Number(event.target.value))}
        />
        <small>
          Tuned for Lumen at {formatStops(pair.lighting.lumen_ratio_stops)}.
          Overall luminance stays at {pair.lighting.luminance}.
        </small>
      </label>

      <dl className={styles.split}>
        <div>
          <dt>Skylight</dt>
          <dd className="mono">{light.skylight.toFixed(1)}</dd>
        </div>
        <div>
          <dt>Directional light</dt>
          <dd className="mono">{light.directional.toFixed(1)}</dd>
        </div>
      </dl>

      <label className={styles.check}>
        <input
          type="checkbox"
          checked={materialsChecked}
          onChange={(event) => setMaterialsChecked(event.target.checked)}
        />
        <span>Materials checked under Pathtrace</span>
      </label>

      {pair.ratio_from_pattern && !dirty && (
        <p className={styles.hint}>
          This ratio was filled in from the accepted pairs.
        </p>
      )}

      <div className={styles.formActions}>
        <Button
          onClick={usePattern}
          disabled={!pattern?.reliable || busy}
          title={
            pattern?.reliable
              ? undefined
              : "No reliable pattern for this sky yet"
          }
        >
          <Wand2 size={14} /> Use pattern
        </Button>
        <Button onClick={save} disabled={!dirty || busy}>
          <Save size={14} /> Save
        </Button>
        <Button
          variant="primary"
          onClick={sendToGate}
          disabled={dirty || saved == null || !pair.materials_checked || busy}
          title={dirty ? "Save your changes first" : undefined}
        >
          <Send size={14} /> Send to gate
        </Button>
      </div>
    </form>
  );
}
