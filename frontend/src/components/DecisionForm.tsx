import { useState } from "react";
import { DECISIONS, MIN_KEEP_NOTE, useReviewerName, validateDecision } from "../lib/decision";

interface Props {
  onSubmit: (d: { decision: string; reviewer: string; note?: string }) => Promise<void>;
}

/** Full decision form for the Agent detail page. */
export function DecisionForm({ onSubmit }: Props) {
  const [reviewer, setReviewer] = useReviewerName();
  const [decision, setDecision] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const problem = validateDecision(decision, reviewer, note);

  async function save() {
    if (problem) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ decision, reviewer: reviewer.trim(), note: note.trim() || undefined });
      setDecision("");
      setNote("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the decision");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="decision-form" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label>
        Your name
        <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={100} />
      </label>
      <fieldset>
        <legend>Decision</legend>
        {DECISIONS.map((d) => (
          <label key={d} className="inline">
            <input type="radio" name="decision" value={d} checked={decision === d}
                   onChange={() => setDecision(d)} />
            {d}
          </label>
        ))}
      </fieldset>
      <label>
        Note {decision === "Keep" ? `(required, at least ${MIN_KEEP_NOTE} characters)` : "(optional)"}
        <textarea rows={3} value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
      </label>
      {problem && decision && <p className="muted" role="note">{problem}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" className="primary" disabled={!!problem || busy}>
        {busy ? "Saving…" : "Save decision"}
      </button>
    </form>
  );
}
