import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { AgentDetail as Detail } from "../api/types";
import { useData } from "../DataContext";
import { DecisionForm } from "../components/DecisionForm";
import { DecisionHistory } from "../components/DecisionHistory";
import { ErrorMessage, Loading } from "../components/StateMessage";
import { breakdownLabel, reasonLabel, yesNo } from "../lib/labels";

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{value === null || value === undefined || value === "" ? <span className="muted">none</span> : value}</dd>
    </>
  );
}

export function AgentDetail() {
  const { id = "" } = useParams();
  const { version } = useData();
  const [agent, setAgent] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);

  const load = useCallback(() => {
    setError(null);
    setNotFound(false);
    api.getAgent(id).then(setAgent).catch((e: Error) => {
      if (e instanceof ApiError && e.status === 404) setNotFound(true);
      else setError(e.message);
    });
  }, [id]);
  useEffect(() => { setAgent(null); load(); }, [load, version]);

  async function decide(body: { decision: string; reviewer: string; note?: string }) {
    await api.recordDecision(id, body);
    load();
  }

  if (notFound) {
    return (
      <div className="state empty">
        <h2>Agent {id} not found</h2>
        <p>It is not in the current register.</p>
        <Link to="/register">Back to the register</Link>
      </div>
    );
  }
  if (error) return <ErrorMessage error={error} onRetry={load} />;
  if (!agent) return <Loading what="agent" />;

  const total = Object.values(agent.score_breakdown).reduce((a, b) => a + b, 0);
  const current = agent.current_decision;

  return (
    <div className="detail">
      <p><Link to="/register">← Register</Link></p>
      <div className="toolbar">
        <h2>{agent.agent_id} · {agent.agent_name}</h2>
        <span className={`badge band-${agent.risk_band.toLowerCase()}`}>{agent.risk_band} · {agent.risk_score}</span>
        <span className="badge">{agent.stage}</span>
        {current && <span className="badge">Decision: {current.decision}</span>}
      </div>

      <div className="columns">
        <section>
          <h3>Cleaned fields</h3>
          <dl className="fields">
            <Field label="Description" value={agent.description} />
            <Field label="Environment" value={agent.environment} />
            <Field label="Owner" value={agent.owner_email} />
            <Field label="Owner status" value={agent.owner_status + (agent.is_orphaned ? " (orphaned)" : "")} />
            <Field label="Created" value={agent.created_date} />
            <Field label="Last modified" value={agent.last_modified_date} />
            <Field label="Last used" value={agent.last_used_date} />
            <Field label="Sensitivity" value={agent.sensitivity_label} />
            <Field label="External sharing" value={yesNo(agent.external_sharing)} />
            <Field label="Authentication" value={agent.authentication} />
            <Field label="Write actions" value={yesNo(agent.write_actions)} />
            <Field label="Connectors" value={agent.data_sources.join(", ")} />
            <Field label="Highest connector tier" value={agent.highest_connector_tier} />
            <Field label="Allocated credits" value={agent.allocated_credits.toLocaleString("en-US")} />
            <Field label="Exported at" value={agent.exported_at} />
          </dl>
        </section>

        <section>
          <h3>Why this score</h3>
          <table className="grid small" aria-label="Score breakdown">
            <tbody>
              {Object.entries(agent.score_breakdown).map(([k, v]) => (
                <tr key={k}><th scope="row">{breakdownLabel(k)}</th><td className="num">{v}</td></tr>
              ))}
              <tr><th scope="row">Total{total > 100 ? " (capped at 100)" : ""}</th>
                <td className="num"><strong>{agent.risk_score}</strong></td></tr>
            </tbody>
          </table>

          <h3>Stage and exemption</h3>
          <dl className="fields">
            <Field label="Stage" value={agent.stage} />
            <Field label="Last activity" value={agent.last_activity_date} />
            <Field label="Days inactive" value={agent.days_inactive} />
            <Field label="Exemption valid until" value={agent.exemption_expires_on} />
          </dl>
          {agent.exemptions.length > 0 && (
            <table className="grid small" aria-label="Exemptions">
              <thead><tr><th>ID</th><th>Reason</th><th>Expires</th><th>Status</th></tr></thead>
              <tbody>
                {agent.exemptions.map((e) => (
                  <tr key={e.exemption_id}>
                    <td>{e.exemption_id}</td><td>{e.reason}</td><td>{e.expires_on ?? "none"}</td><td>{e.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <section>
          <h3>Notice recipients</h3>
          {agent.notice_recipients.length === 0
            ? <p className="muted">No notice at stage {agent.stage}.</p>
            : <ul>{agent.notice_recipients.map((r) => <li key={r}>{r}</li>)}</ul>}

          <h3>Issues</h3>
          {agent.issues.length === 0
            ? <p className="muted">No data issues.</p>
            : <ul>{agent.issues.map((c, i) => <li key={`${c}-${i}`}><code>{c}</code></li>)}</ul>}

          <h3>Review queue</h3>
          {agent.in_review_queue
            ? <p>Rank {agent.queue_rank}: {agent.queue_reasons.map(reasonLabel).join("; ")}</p>
            : <p className="muted">Not in the review queue.</p>}
        </section>
      </div>

      <section>
        <h3>Decision history</h3>
        <DecisionHistory decisions={agent.decisions} />
        <h3>Record a decision</h3>
        <p className="muted">A new decision does not delete earlier ones. The newest is the current decision.</p>
        <DecisionForm onSubmit={decide} />
      </section>
    </div>
  );
}
