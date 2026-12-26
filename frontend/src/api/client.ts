import type {
  AgentDetail, AgentPage, AgentQuery, DecisionRow, ImportResult, QueueItem, Summary,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** Turn a FastAPI error body into one readable sentence. */
function detailText(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => (d as { msg?: string }).msg ?? "invalid input").join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, init);
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?");
  }
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detailText(body, `Request failed (${res.status})`));
  }
  return (await res.json()) as T;
}

export const api = {
  /** Returns null when nothing has been imported yet. */
  async getSummary(): Promise<Summary | null> {
    try {
      return await request<Summary>("/api/summary");
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  },

  getAgents(query: AgentQuery): Promise<AgentPage> {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") params.set(key, String(value));
    }
    return request<AgentPage>(`/api/agents?${params}`);
  },

  getAgent(id: string): Promise<AgentDetail> {
    return request<AgentDetail>(`/api/agents/${encodeURIComponent(id)}`);
  },

  getQueue(): Promise<{ total: number; items: QueueItem[] }> {
    return request("/api/review-queue");
  },

  recordDecision(
    id: string,
    body: { decision: string; reviewer: string; note?: string },
  ): Promise<{ decisions: DecisionRow[]; current_decision: DecisionRow }> {
    return request(`/api/agents/${encodeURIComponent(id)}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },

  importFiles(files: Record<"agents" | "employees" | "connectors" | "exemptions", File>): Promise<ImportResult> {
    const form = new FormData();
    for (const [kind, file] of Object.entries(files)) form.append(kind, file);
    return request<ImportResult>("/api/imports", { method: "POST", body: form });
  },

  exportUrl: `${BASE}/api/exports/register.csv`,
};
