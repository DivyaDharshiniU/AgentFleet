import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { QueueItem } from "../api/types";
import { useData } from "../DataContext";
import { QuickDecision } from "../components/QuickDecision";
import { EmptyState, ErrorMessage, Loading } from "../components/StateMessage";
import { useReviewerName } from "../lib/decision";
import { reasonLabel } from "../lib/labels";

export function ReviewQueue() {
  const { version, openUpload } = useData();
  const [reviewer, setReviewer] = useReviewerName();
  const [items, setItems] = useState<QueueItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    api.getQueue().then((q) => setItems(q.items)).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load, version]);

  async function decide(id: string, body: { decision: string; reviewer: string; note?: string }) {
    await api.recordDecision(id, body);
    load(); // the decided agent leaves the queue
  }

  if (error) return <ErrorMessage error={error} onRetry={load} />;
  if (!items) return <Loading what="review queue" />;

  return (
    <div>
      <div className="toolbar">
        <h2>Review queue</h2>
        <span className="muted">{items.length} open</span>
      </div>
      <div className="filters">
        <label>
          Your name (recorded with each decision)
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={100} />
        </label>
      </div>
      {items.length === 0 ? (
        <EmptyState>
          <h2>Nothing to review</h2>
          <p>Either every queued agent has a decision, or no data has been imported.</p>
          <button onClick={openUpload}>Upload data</button>
        </EmptyState>
      ) : (
        <table className="grid">
          <thead>
            <tr><th>#</th><th>Agent</th><th>Band</th><th>Score</th><th>Stage</th><th>Days inactive</th>
              <th>Owner</th><th>Reasons</th><th>Decision</th></tr>
          </thead>
          <tbody>
            {items.map((q) => (
              <tr key={q.agent_id}>
                <td className="num">{q.queue_rank}</td>
                <td><Link to={`/agents/${q.agent_id}`}>{q.agent_id}</Link><div className="muted">{q.agent_name}</div></td>
                <td><span className={`badge band-${q.risk_band.toLowerCase()}`}>{q.risk_band}</span></td>
                <td className="num">{q.risk_score}</td>
                <td>{q.stage}</td>
                <td className="num">{q.days_inactive ?? "–"}</td>
                <td>{q.owner_status}</td>
                <td><ul className="reasons">{q.reasons.map((r) => <li key={r}>{reasonLabel(r)}</li>)}</ul></td>
                <td><QuickDecision agentId={q.agent_id} reviewer={reviewer} onSubmit={(b) => decide(q.agent_id, b)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
