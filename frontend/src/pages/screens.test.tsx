import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import type { AgentDetail as Detail, QueueItem, Summary } from "../api/types";
import { AgentDetail } from "./AgentDetail";
import { DataQuality } from "./DataQuality";
import { ReviewQueue } from "./ReviewQueue";

vi.mock("../api/client", async (orig) => {
  const actual = await orig<typeof import("../api/client")>();
  return {
    ...actual,
    api: { ...actual.api, getAgent: vi.fn(), getQueue: vi.fn(), recordDecision: vi.fn(), getSummary: vi.fn() },
  };
});

const detail = (over: Partial<Detail> = {}): Detail => ({
  agent_id: "AGT-0007", agent_name: "Seven", description: null, owner_email: null, environment: "Production",
  created_date: "2026-01-01", last_modified_date: null, last_used_date: null, sensitivity_label: "Confidential",
  external_sharing: true, authentication: "None", write_actions: false, data_sources: ["Teams", "Jira"],
  highest_connector_tier: "Medium", allocated_credits: 1200, exported_at: "2026-12-15T06:00:00Z",
  owner_status: "Unknown", is_orphaned: true, last_activity_date: "2026-01-01", days_inactive: 348, stage: "Retire",
  exemption_expires_on: null, risk_score: 85, risk_band: "Critical",
  score_breakdown: { sensitivity: 25, external_sharing: 20, authentication: 15, write_actions: 0,
    connector_tier: 5, orphaned: 15, blank_description: 5 },
  notice_recipients: ["ai-governance@kestrelridge.example"], queue_reasons: ["HIGH_RISK", "ORPHANED"],
  in_review_queue: true, queue_rank: 2, issues: ["OWNER_MISSING", "INVALID_CREDITS"], owner: null,
  exemptions: [], decisions: [], current_decision: null, ...over,
});

const queueItem = (id: string, rank: number): QueueItem => ({
  queue_rank: rank, agent_id: id, agent_name: `Name ${id}`, owner_email: null, owner_status: "Unknown",
  stage: "Retire", risk_band: "High", risk_score: 60, days_inactive: 100, reasons: ["HIGH_RISK", "STAGE_RETIRE"],
});

beforeEach(() => vi.resetAllMocks());

function renderDetail() {
  render(
    <MemoryRouter initialEntries={["/agents/AGT-0007"]}>
      <Routes><Route path="/agents/:id" element={<AgentDetail />} /></Routes>
    </MemoryRouter>,
  );
}

describe("AgentDetail", () => {
  it("shows fields, the score breakdown with total, issues, recipients and reasons", async () => {
    vi.mocked(api.getAgent).mockResolvedValue(detail());
    renderDetail();
    expect(await screen.findByText(/AGT-0007 · Seven/)).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Score breakdown" });
    expect(within(table).getByText("Sensitivity label")).toBeInTheDocument();
    expect(table).toHaveTextContent(/Total85$/);
    expect(screen.getByText("OWNER_MISSING")).toBeInTheDocument();
    expect(screen.getByText("ai-governance@kestrelridge.example")).toBeInTheDocument();
    expect(screen.getByText(/High or critical risk; Orphaned/)).toBeInTheDocument();
    expect(screen.getByText("Teams, Jira")).toBeInTheDocument();
  });

  it("labels the total as capped when the points add up to more than 100", async () => {
    vi.mocked(api.getAgent).mockResolvedValue(detail({
      risk_score: 100,
      score_breakdown: { sensitivity: 40, external_sharing: 20, authentication: 15, write_actions: 10,
        connector_tier: 10, orphaned: 15, blank_description: 5 },
    }));
    renderDetail();
    expect(await screen.findByRole("table", { name: "Score breakdown" })).toHaveTextContent(/Total \(capped at 100\)100$/);
  });

  it("shows a not-found message for an agent outside the register", async () => {
    vi.mocked(api.getAgent).mockRejectedValue(new ApiError(404, "agent not found"));
    renderDetail();
    expect(await screen.findByText("Agent AGT-0007 not found")).toBeInTheDocument();
  });

  it("records a decision, reloads, and shows both rows newest first", async () => {
    const first = { id: 1, decision: "Keep" as const, note: "needed for audit", reviewer: "Ann", decided_at: "2026-12-01T10:00:00Z" };
    const second = { id: 2, decision: "Retire" as const, note: null, reviewer: "Bob", decided_at: "2026-12-02T10:00:00Z" };
    vi.mocked(api.getAgent)
      .mockResolvedValueOnce(detail({ decisions: [first], current_decision: first }))
      .mockResolvedValue(detail({ decisions: [second, first], current_decision: second }));
    vi.mocked(api.recordDecision).mockResolvedValue({ decisions: [second, first], current_decision: second });
    renderDetail();
    await screen.findByLabelText("Decision history");
    await userEvent.type(screen.getByLabelText("Your name"), "Bob");
    await userEvent.click(screen.getByLabelText("Retire"));
    await userEvent.click(screen.getByRole("button", { name: "Save decision" }));
    expect(api.recordDecision).toHaveBeenCalledWith("AGT-0007", { decision: "Retire", reviewer: "Bob", note: undefined });
    await screen.findByText("Decision: Retire");
    const items = within(screen.getByLabelText("Decision history")).getAllByRole("listitem");
    expect(items.map((li) => li.querySelector("strong")?.textContent)).toEqual(["Retire", "Keep"]);
  });
});

describe("ReviewQueue", () => {
  it("lists rows in order with reasons", async () => {
    vi.mocked(api.getQueue).mockResolvedValue({ total: 2, items: [queueItem("AGT-0002", 1), queueItem("AGT-0001", 2)] });
    render(<MemoryRouter><ReviewQueue /></MemoryRouter>);
    const rows = await screen.findAllByRole("row");
    expect(rows[1]).toHaveTextContent("AGT-0002");
    expect(rows[2]).toHaveTextContent("AGT-0001");
    expect(rows[1]).toHaveTextContent("Stage: Retire");
  });

  it("removes a row after a decision because the queue is reloaded", async () => {
    vi.mocked(api.getQueue)
      .mockResolvedValueOnce({ total: 2, items: [queueItem("AGT-0002", 1), queueItem("AGT-0001", 2)] })
      .mockResolvedValue({ total: 1, items: [queueItem("AGT-0001", 2)] });
    vi.mocked(api.recordDecision).mockResolvedValue({ decisions: [], current_decision: {} as never });
    render(<MemoryRouter><ReviewQueue /></MemoryRouter>);
    await screen.findByText("AGT-0002");
    await userEvent.type(screen.getByLabelText(/Your name/), "Ann");
    await userEvent.click(screen.getByRole("button", { name: "Disable AGT-0002" }));
    expect(api.recordDecision).toHaveBeenCalledWith("AGT-0002", { decision: "Disable", reviewer: "Ann", note: undefined });
    await screen.findByText("1 open");
    expect(screen.queryByRole("link", { name: "AGT-0002" })).toBeNull();
  });

  it("blocks decisions until a name is typed", async () => {
    vi.mocked(api.getQueue).mockResolvedValue({ total: 1, items: [queueItem("AGT-0001", 1)] });
    render(<MemoryRouter><ReviewQueue /></MemoryRouter>);
    await screen.findByText("AGT-0001");
    expect(screen.getByRole("button", { name: "Retire AGT-0001" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Your name/), "A");
    expect(screen.getByRole("button", { name: "Retire AGT-0001" })).toBeEnabled();
  });

  it("shows an empty message when nothing is left", async () => {
    vi.mocked(api.getQueue).mockResolvedValue({ total: 0, items: [] });
    render(<MemoryRouter><ReviewQueue /></MemoryRouter>);
    expect(await screen.findByText("Nothing to review")).toBeInTheDocument();
  });
});

describe("DataQuality", () => {
  const summary = {
    rows_in_file: 311, duplicate_rows_removed: 11, agents_in_register: 300, valid_exemptions: 8,
    issue_counts: { "INVALID_DATE:created_date": 3, OWNER_MISSING: 11 },
    exemption_issue_counts: { EXEMPTION_UNKNOWN_AGENT: 1, EXEMPTION_EXPIRED: 3 },
  } as unknown as Summary;

  it("shows rows read, duplicates, issue counts and exemption problems", async () => {
    vi.mocked(api.getSummary).mockResolvedValue(summary);
    render(<MemoryRouter><DataQuality /></MemoryRouter>);
    expect(await screen.findByText("311")).toBeInTheDocument();
    expect(screen.getByText("11", { selector: "dd" })).toBeInTheDocument();
    const issues = screen.getByRole("table", { name: "Issue counts" });
    expect(issues).toHaveTextContent("INVALID_DATE:created_date3");
    expect(screen.getByRole("table", { name: "Exemption problems" })).toHaveTextContent("EXEMPTION_EXPIRED3");
  });

  it("shows an empty state before any upload", async () => {
    vi.mocked(api.getSummary).mockResolvedValue(null);
    render(<MemoryRouter><DataQuality /></MemoryRouter>);
    expect(await screen.findByText("No data yet")).toBeInTheDocument();
  });
});
