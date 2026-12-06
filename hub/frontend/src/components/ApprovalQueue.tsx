import { useState } from "react";
import type { Incident } from "../api/types";
import { decideIncident } from "../api/client";
import { whatWillRun } from "../api/whitelist";
import { CommandBox } from "./CommandBox";
import { Modal } from "./Modal";

interface Props {
  incidents: Incident[];
  onDecided: () => void;
}

/** Tier 2 reasoning is stored as "Gemini (confidence 0.95): text". */
function parseReasoning(reasoning: string): { confidence: number | null; text: string } {
  const m = reasoning.match(/^Gemini \(confidence (\d+(?:\.\d+)?)\): ([\s\S]*)$/);
  return m ? { confidence: Math.round(Number(m[1]) * 100), text: m[2] } : { confidence: null, text: reasoning };
}

function ApprovalCard({ incident: i, onDecided }: { incident: Incident; onDecided: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { confidence, text } = parseReasoning(i.reasoning);
  const run = whatWillRun(i.action, i.command);

  async function decide(approve: boolean) {
    setBusy(true);
    setError(null);
    try {
      await decideIncident(i.id, approve);
      onDecided();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  }

  return (
    <article className="approval-card">
      <header className="approval-header">
        <strong>{i.container_name}</strong>
        <span className="hint">
          #{i.id} · {i.signal} · {i.diagnosis_tier}
          {confidence !== null && ` · AI confidence ${confidence}%`} · {new Date(i.detected_at).toLocaleString()}
        </span>
      </header>

      <div>
        <h3>Problem</h3>
        <p>{text || "No explanation was given."}</p>
      </div>

      {i.fix_description && (
        <div>
          <h3>
            What the fix does <span className="ai-note">written by AI, check it against the command</span>
          </h3>
          <p>{i.fix_description}</p>
        </div>
      )}

      <div>
        <h3>{run ? "What will run" : "Proposed fix"}</h3>
        <CommandBox action={i.action} command={i.command} />
      </div>

      <details>
        <summary>Show logs used</summary>
        <pre className="command-box approval-logs">{i.log_snippet || "No logs were captured."}</pre>
      </details>

      {error && <div className="form-error">{error}</div>}

      <div className="button-row">
        {run && (
          <button className="action" disabled={busy} onClick={() => setConfirming(true)}>
            Approve and run…
          </button>
        )}
        <button className="reject" disabled={busy} onClick={() => decide(false)}>
          Reject
        </button>
      </div>

      {confirming && run && (
        <Modal title={`Run this on ${i.container_name}?`} onClose={() => !busy && setConfirming(false)}>
          <CommandBox action={i.action} command={i.command} />
          <div className="modal-actions">
            <button className="secondary" disabled={busy} onClick={() => setConfirming(false)}>
              Cancel
            </button>
            <button className="action" disabled={busy} onClick={() => decide(true)}>
              {busy ? "Approving…" : "Approve and run"}
            </button>
          </div>
        </Modal>
      )}
    </article>
  );
}

export function ApprovalQueue({ incidents, onDecided }: Props) {
  const pending = incidents.filter((i) => i.status === "pending_approval");

  return (
    <section className="panel">
      <h2>Pending Approval</h2>
      {pending.length === 0 ? (
        <div className="empty">Nothing waiting on you. Good.</div>
      ) : (
        <div className="approval-list">
          {pending.map((i) => (
            <ApprovalCard key={i.id} incident={i} onDecided={onDecided} />
          ))}
        </div>
      )}
    </section>
  );
}
