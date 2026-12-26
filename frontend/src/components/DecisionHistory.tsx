import type { DecisionRow } from "../api/types";
import { formatTime } from "../lib/labels";

/** Shows every decision, newest first. The first row is the current decision. */
export function DecisionHistory({ decisions }: { decisions: DecisionRow[] }) {
  if (decisions.length === 0) return <p className="muted">No decisions recorded yet.</p>;
  const newestFirst = [...decisions].sort((a, b) => b.id - a.id);
  return (
    <ol className="history" aria-label="Decision history">
      {newestFirst.map((d, i) => (
        <li key={d.id}>
          <strong>{d.decision}</strong>
          {i === 0 && <span className="badge"> current</span>}
          {" by "}{d.reviewer}{" on "}{formatTime(d.decided_at)}
          {d.note && <div className="note">{d.note}</div>}
        </li>
      ))}
    </ol>
  );
}
