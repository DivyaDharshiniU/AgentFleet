import { Link } from "react-router-dom";
import type { AgentRow } from "../api/types";

export interface Column {
  key: string;
  label: string;
}

export const COLUMNS: Column[] = [
  { key: "agent_id", label: "Agent" },
  { key: "agent_name", label: "Name" },
  { key: "owner_status", label: "Owner status" },
  { key: "stage", label: "Stage" },
  { key: "risk_score", label: "Score" },
  { key: "risk_band", label: "Band" },
  { key: "issue_count", label: "Issues" },
];

interface Props {
  items: AgentRow[];
  sort: string;
  order: "asc" | "desc";
  onSort: (key: string) => void;
}

export function AgentTable({ items, sort, order, onSort }: Props) {
  const ariaSort = (key: string) =>
    sort === key ? (order === "asc" ? "ascending" : "descending") : "none";
  return (
    <table className="grid">
      <thead>
        <tr>
          {COLUMNS.map((c) => (
            <th key={c.key} aria-sort={ariaSort(c.key)}>
              <button className="link" onClick={() => onSort(c.key)}>
                {c.label}
                {sort === c.key ? (order === "asc" ? " ▲" : " ▼") : ""}
              </button>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {items.map((a) => (
          <tr key={a.agent_id}>
            <td><Link to={`/agents/${a.agent_id}`}>{a.agent_id}</Link></td>
            <td>{a.agent_name}</td>
            <td>{a.owner_status}</td>
            <td>{a.stage}</td>
            <td className="num">{a.risk_score}</td>
            <td><span className={`badge band-${a.risk_band.toLowerCase()}`}>{a.risk_band}</span></td>
            <td className="num">{a.issue_count}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
