import { ArrowRight } from "lucide-react";
import type { CSSProperties } from "react";

import { useStages, useSystem } from "@/api/queries";
import type { Evidence } from "@/api/types";
import { EvidenceBadge, Panel, StatusBadge } from "@/components/ui";
import { EVIDENCE } from "@/lib/status";

import styles from "./pipeline.module.css";

const SYSTEM_COLOR: Record<string, string> = {
  "DaVinci Resolve": "var(--state-review)",
  "Unreal Engine": "var(--state-processing)",
  "Rembrand model": "var(--state-marked)",
  Pipeline: "var(--text-muted)",
};

const EVIDENCE_ORDER: Evidence[] = ["fact", "reported", "proposal", "plan"];

/** Section 4 of "Path traced realism for virtual production" (Akshat Singh). */
const OPEN_POINTS = [
  "How the composite comes back is not decided. It could be a key, or something like corridor key.",
  "Where the toolchain runs is not decided: on-prem, cloud or split.",
  "Which toggles the panel offers depends on how the solution turns out.",
  "The gate review criteria, and who reviews, are not stated.",
  "Whether a pattern exists in the light ratios is unknown and has to be tested.",
];

const SIMULATED = { label: "Simulated", color: "var(--state-marked)" };
const CONNECTED = { label: "Connected", color: "var(--state-approved)" };

/** Explains the round trip, how sure each step is, and where the real model plugs in. */
export function PipelinePage() {
  const { data: stages = [] } = useStages();
  const { data: system } = useSystem();

  return (
    <div className={styles.page}>
      <header className={styles.intro}>
        <h1>How a shot travels</h1>
        <p>
          A producer marks shots in the edit. Each shot leaves Resolve, gets a
          new background, and comes back on the track above the original for a
          person to approve.
        </p>
      </header>

      <Panel title={`The ${stages.length} stages`}>
        <ol className={styles.flow}>
          {stages.map((stage, index) => (
            <li key={stage.key} className={styles.step}>
              <article
                className={styles.card}
                style={
                  { "--tone": SYSTEM_COLOR[stage.system] } as CSSProperties
                }
              >
                <span className={styles.system}>{stage.system}</span>
                <h2>
                  {index + 1}. {stage.title}
                </h2>
                <p>{stage.description}</p>
                <p className={styles.io}>
                  <span>In</span> {stage.inputs.join(" · ")}
                </p>
                <p className={styles.io}>
                  <span>Out</span> {stage.outputs.join(" · ")}
                </p>
                <EvidenceBadge evidence={stage.evidence} />
                <p className={styles.estimate}>{stage.real_estimate}</p>
                {stage.open_decision && (
                  <p className={styles.open}>
                    Open decision: {stage.open_decision}
                  </p>
                )}
              </article>
              {index < stages.length - 1 && (
                <ArrowRight size={16} className={styles.arrow} />
              )}
            </li>
          ))}
        </ol>
      </Panel>

      <div className={styles.columns}>
        <Panel title="How to read the labels">
          <ul className={styles.legend}>
            {EVIDENCE_ORDER.map((evidence) => (
              <li key={evidence}>
                <EvidenceBadge evidence={evidence} />
                <span>{EVIDENCE[evidence].meaning}</span>
              </li>
            ))}
          </ul>
        </Panel>

        {/* Says what is simulated: hidden in presentation mode. */}
        <div data-sim-note>
          <Panel title="External systems in this build">
            <ul className={styles.integrations}>
              {system?.integrations.map((integration) => (
                <li key={integration.name}>
                  <div>
                    <strong>{integration.name}</strong>
                    <p>{integration.role}</p>
                    <p className={styles.adapter}>{integration.adapter}</p>
                  </div>
                  <StatusBadge
                    status={integration.simulated ? SIMULATED : CONNECTED}
                  />
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>

      <Panel title="Open points in Whisper's plan (11 Nov 2026)">
        <ul className={styles.openPoints}>
          {OPEN_POINTS.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      </Panel>

      {/* Says what is simulated: hidden in presentation mode. */}
      <div data-sim-note>
        <Panel title="Connecting the real model">
          <ol className={styles.howTo}>
            <li>
              Implement the four methods in{" "}
              <code>backend/src/vp_studio/adapters/model/rembrand_http.py</code>
              . The contract is the interface in{" "}
              <code>ports/model_client.py</code>.
            </li>
            <li>
              Set <code>VPS_MODEL_BACKEND=rembrand</code> and{" "}
              <code>VPS_REMBRAND_API_URL</code>, then restart the backend.
            </li>
            <li>
              Nothing else changes: the stages, the delivery checks and this
              interface only know the interface, not which model is behind it.
            </li>
          </ol>
        </Panel>
      </div>
    </div>
  );
}
