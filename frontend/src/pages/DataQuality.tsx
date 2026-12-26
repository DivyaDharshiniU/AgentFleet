import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { Summary } from "../api/types";
import { useData } from "../DataContext";
import { EmptyState, ErrorMessage, Loading } from "../components/StateMessage";

export function DataQuality() {
  const { version, openUpload } = useData();
  const [summary, setSummary] = useState<Summary | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    api.getSummary().then(setSummary).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load, version]);

  if (error) return <ErrorMessage error={error} onRetry={load} />;
  if (summary === undefined) return <Loading what="data quality" />;
  if (summary === null) {
    return (
      <EmptyState>
        <h2>No data yet</h2>
        <p>Upload the four CSV files to see data quality results.</p>
        <button className="primary" onClick={openUpload}>Upload data</button>
      </EmptyState>
    );
  }

  const issues = Object.entries(summary.issue_counts);
  const exemptionIssues = Object.entries(summary.exemption_issue_counts);
  return (
    <div>
      <h2>Data quality</h2>
      <dl className="fields wide">
        <dt>Agent rows read</dt><dd>{summary.rows_in_file}</dd>
        <dt>Duplicate rows removed</dt><dd>{summary.duplicate_rows_removed}</dd>
        <dt>Agents in the register</dt><dd>{summary.agents_in_register}</dd>
        <dt>Agents with a valid exemption</dt><dd>{summary.valid_exemptions}</dd>
      </dl>

      <div className="columns">
        <section>
          <h3>Issues found in agents</h3>
          {issues.length === 0 ? <p className="muted">No issues found.</p> : (
            <table className="grid small" aria-label="Issue counts">
              <thead><tr><th>Issue code</th><th className="num">Count</th></tr></thead>
              <tbody>
                {issues.map(([code, n]) => (
                  <tr key={code}><td><code>{code}</code></td><td className="num">{n}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section>
          <h3>Exemption problems</h3>
          <table className="grid small" aria-label="Exemption problems">
            <thead><tr><th>Problem</th><th className="num">Rows</th></tr></thead>
            <tbody>
              {exemptionIssues.map(([code, n]) => (
                <tr key={code}><td><code>{code}</code></td><td className="num">{n}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}
