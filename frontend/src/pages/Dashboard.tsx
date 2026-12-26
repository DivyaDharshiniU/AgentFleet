import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { BANDS, STAGES, type Summary } from "../api/types";
import { useData } from "../DataContext";
import { EmptyState, ErrorMessage, Loading } from "../components/StateMessage";

const number = new Intl.NumberFormat("en-US");
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <div className="kpi">
      <div className="kpi-value">{value}</div>
      <div className="kpi-label">{label}</div>
    </div>
  );
}

function CountTable({ title, keys, counts }: { title: string; keys: readonly string[]; counts: Record<string, number> }) {
  return (
    <table className="grid small" aria-label={title}>
      <caption>{title}</caption>
      <tbody>
        {keys.map((k) => (
          <tr key={k}><th scope="row">{k}</th><td className="num">{number.format(counts[k] ?? 0)}</td></tr>
        ))}
      </tbody>
    </table>
  );
}

export function Dashboard() {
  const { version, openUpload } = useData();
  const [summary, setSummary] = useState<Summary | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    setSummary(undefined);
    api.getSummary().then(setSummary).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load, version]);

  if (error) return <ErrorMessage error={error} onRetry={load} />;
  if (summary === undefined) return <Loading what="dashboard" />;
  if (summary === null) {
    return (
      <EmptyState>
        <h2>No data yet</h2>
        <p>Upload the four CSV files (agents, employees, connectors, exemptions) to build the register.</p>
        <button className="primary" onClick={openUpload}>Upload data</button>
      </EmptyState>
    );
  }

  return (
    <div>
      <div className="toolbar">
        <h2>Dashboard</h2>
        <span className="muted">As of {summary.as_of_date}</span>
        <span className="spacer" />
        <button onClick={openUpload}>Upload data</button>
        <a className="button" href={api.exportUrl} download>Download register CSV</a>
      </div>

      <div className="kpis">
        <Kpi label="Agents in register" value={number.format(summary.agents_in_register)} />
        <Kpi label="Orphaned agents" value={number.format(summary.orphaned_agents)} />
        <Kpi label="Review queue" value={number.format(summary.review_queue_size)} />
        <Kpi label="Average risk score" value={summary.average_risk_score.toFixed(2)} />
        <Kpi label="Total credits" value={number.format(summary.total_allocated_credits)} />
        <Kpi label="Reclaimable credits" value={number.format(summary.reclaimable_credits)} />
        <Kpi label="Reclaimable (USD)" value={usd.format(summary.reclaimable_usd)} />
        <Kpi label="Valid exemptions" value={number.format(summary.valid_exemptions)} />
      </div>

      <div className="columns">
        <CountTable title="Agents by stage" keys={STAGES} counts={summary.stage_counts} />
        <CountTable title="Agents by risk band" keys={BANDS} counts={summary.risk_band_counts} />
        <section>
          <h3>Top 10 in the review queue</h3>
          {summary.review_queue_top_10.length === 0 ? (
            <p className="muted">The queue is empty.</p>
          ) : (
            <ol className="top10">
              {summary.review_queue_top_10.map((id) => (
                <li key={id}><Link to={`/agents/${id}`}>{id}</Link></li>
              ))}
            </ol>
          )}
          <p><Link to="/queue">Open the review queue</Link></p>
        </section>
      </div>
    </div>
  );
}
