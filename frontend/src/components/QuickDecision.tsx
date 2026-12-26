import { useState } from "react";
import { MIN_KEEP_NOTE, validateDecision } from "../lib/decision";

interface Props {
  agentId: string;
  reviewer: string;
  onSubmit: (d: { decision: string; reviewer: string; note?: string }) => Promise<void>;
}

/** Keep, Disable and Retire buttons for one queue row. Keep opens a note box. */
export function QuickDecision({ agentId, reviewer, onSubmit }: Props) {
  const [keeping, setKeeping] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const noName = !reviewer.trim();

  async function send(decision: string, noteText?: string) {
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ decision, reviewer: reviewer.trim(), note: noteText?.trim() || undefined });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the decision");
    } finally {
      setBusy(false);
    }
  }

  const keepProblem = validateDecision("Keep", reviewer, note);

  return (
    <div className="quick">
      <div className="actions-inline">
        <button disabled={noName || busy} title={noName ? "Enter your name above first" : undefined}
                aria-label={`Keep ${agentId}`} onClick={() => setKeeping(true)}>Keep</button>
        <button disabled={noName || busy} title={noName ? "Enter your name above first" : undefined}
                aria-label={`Disable ${agentId}`} onClick={() => void send("Disable")}>Disable</button>
        <button disabled={noName || busy} title={noName ? "Enter your name above first" : undefined}
                aria-label={`Retire ${agentId}`} onClick={() => void send("Retire")}>Retire</button>
      </div>
      {keeping && (
        <div className="keep-box">
          <label>
            Why keep {agentId}? (at least {MIN_KEEP_NOTE} characters)
            <textarea rows={2} value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
          </label>
          <div className="actions-inline">
            <button className="primary" disabled={!!keepProblem || busy}
                    aria-label={`Save keep for ${agentId}`} onClick={() => void send("Keep", note)}>Save</button>
            <button disabled={busy} onClick={() => { setKeeping(false); setNote(""); }}>Cancel</button>
          </div>
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  );
}
