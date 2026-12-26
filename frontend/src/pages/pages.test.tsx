import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { AgentPage, Summary } from "../api/types";
import { UploadDialog } from "../components/UploadDialog";
import { Dashboard } from "./Dashboard";
import { Register } from "./Register";

vi.mock("../api/client", async (orig) => {
  const actual = await orig<typeof import("../api/client")>();
  return { ...actual, api: { ...actual.api, getSummary: vi.fn(), getAgents: vi.fn(), importFiles: vi.fn() } };
});

const summary: Summary = {
  as_of_date: "2026-12-15", rows_in_file: 12, duplicate_rows_removed: 2, agents_in_register: 10,
  stage_counts: { Active: 6, Notify: 1, Warn: 0, Disable: 2, Retire: 1, Exempt: 0, "Data issue": 0 },
  risk_band_counts: { Low: 4, Medium: 3, High: 2, Critical: 1 }, average_risk_score: 37.5,
  orphaned_agents: 3, review_queue_size: 5, review_queue_top_10: ["AGT-0003", "AGT-0001"],
  notifications_by_stage: { Notify: 1, Warn: 0, Disable: 2, Retire: 1 }, notifications_to_governance_mailbox: 3,
  total_allocated_credits: 12000, reclaimable_credits: 3000, reclaimable_usd: 30, issue_counts: {},
  exemption_issue_counts: { EXEMPTION_UNKNOWN_AGENT: 0, EXEMPTION_EXPIRED: 0 }, valid_exemptions: 1,
};

const page = (total: number, items: AgentPage["items"] = []): AgentPage => ({ items, total, page: 1, page_size: 25 });

beforeEach(() => vi.resetAllMocks());

describe("Dashboard", () => {
  it("shows an empty-state message before any upload", async () => {
    vi.mocked(api.getSummary).mockResolvedValue(null);
    render(<MemoryRouter><Dashboard /></MemoryRouter>);
    expect(await screen.findByText("No data yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload data" })).toBeInTheDocument();
  });

  it("shows KPIs, counts and the top-10 links from the summary", async () => {
    vi.mocked(api.getSummary).mockResolvedValue(summary);
    render(<MemoryRouter><Dashboard /></MemoryRouter>);
    expect(await screen.findByText("Agents in register")).toBeInTheDocument();
    expect(screen.getByText("$30.00")).toBeInTheDocument();
    expect(screen.getByText("37.50")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Agents by stage" })).toHaveTextContent("Data issue0");
    expect(screen.getByRole("link", { name: "AGT-0003" })).toHaveAttribute("href", "/agents/AGT-0003");
  });

  it("shows an error with a retry button when the server fails", async () => {
    vi.mocked(api.getSummary).mockRejectedValueOnce(new Error("Cannot reach the server."));
    vi.mocked(api.getSummary).mockResolvedValueOnce(summary);
    render(<MemoryRouter><Dashboard /></MemoryRouter>);
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the server.");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Agents in register")).toBeInTheDocument();
  });
});

describe("Register", () => {
  it("shows the empty state when nothing is imported", async () => {
    vi.mocked(api.getAgents).mockResolvedValue(page(0));
    render(<MemoryRouter><Register /></MemoryRouter>);
    expect(await screen.findByText("The register is empty")).toBeInTheDocument();
  });

  it("queries the API with the selected filter and resets to page 1", async () => {
    vi.mocked(api.getAgents).mockResolvedValue(page(1, [{
      agent_id: "AGT-0001", agent_name: "Alpha", owner_email: null, environment: "Test", owner_status: "Unknown",
      is_orphaned: true, stage: "Retire", risk_score: 80, risk_band: "Critical", days_inactive: 100,
      issue_count: 1, in_review_queue: true, current_decision: null,
    }]));
    render(<MemoryRouter><Register /></MemoryRouter>);
    expect(await screen.findByText("Alpha")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Stage"), "Retire");
    await waitFor(() =>
      expect(vi.mocked(api.getAgents)).toHaveBeenLastCalledWith(expect.objectContaining({ stage: "Retire", page: 1 })));
  });

  it("says so when filters match nothing, without the empty-register message", async () => {
    vi.mocked(api.getAgents).mockResolvedValueOnce(page(3, []));
    vi.mocked(api.getAgents).mockResolvedValue(page(0));
    render(<MemoryRouter><Register /></MemoryRouter>);
    await screen.findByLabelText("Stage");
    await userEvent.selectOptions(screen.getByLabelText("Stage"), "Warn");
    expect(await screen.findByText("No agents match these filters.")).toBeInTheDocument();
    expect(screen.queryByText("The register is empty")).toBeNull();
  });

  it("sorts descending when the same header is clicked twice", async () => {
    vi.mocked(api.getAgents).mockResolvedValue(page(1, [{
      agent_id: "AGT-0001", agent_name: "Alpha", owner_email: null, environment: "Test", owner_status: "Active",
      is_orphaned: false, stage: "Active", risk_score: 5, risk_band: "Low", days_inactive: 1,
      issue_count: 0, in_review_queue: false, current_decision: null,
    }]));
    render(<MemoryRouter><Register /></MemoryRouter>);
    await screen.findByText("Alpha");
    await userEvent.click(screen.getByRole("button", { name: /^Score/ }));
    await userEvent.click(screen.getByRole("button", { name: /^Score/ }));
    await waitFor(() =>
      expect(vi.mocked(api.getAgents)).toHaveBeenLastCalledWith(
        expect.objectContaining({ sort: "risk_score", order: "desc" })));
  });
});

describe("UploadDialog", () => {
  const file = (name: string) => new File(["a,b\n"], name, { type: "text/csv" });

  it("keeps Upload disabled until all four files are chosen, then submits them", async () => {
    vi.mocked(api.importFiles).mockResolvedValue({
      import_run_id: 1, as_of_date: "2026-12-15", rows_in_file: 5, duplicate_rows_removed: 1,
      agents_in_register: 4, employees_loaded: 2, connectors_loaded: 3, exemption_rows: 1, valid_exemptions: 0,
      exemption_issue_counts: {}, issue_counts: {},
    });
    const onImported = vi.fn();
    const { container } = render(<UploadDialog onClose={vi.fn()} onImported={onImported} />);
    const upload = screen.getByRole("button", { name: "Upload" });
    expect(upload).toBeDisabled();
    const inputs = container.querySelectorAll<HTMLInputElement>('input[type="file"]');
    expect(inputs).toHaveLength(4);
    const names = ["agents", "employees", "connectors", "exemptions"];
    for (let i = 0; i < 3; i++) await userEvent.upload(inputs[i], file(`${names[i]}.csv`));
    expect(upload).toBeDisabled();
    await userEvent.upload(inputs[3], file("exemptions.csv"));
    expect(upload).toBeEnabled();
    await userEvent.click(upload);
    expect(await screen.findByText(/4 agents in the register/)).toBeInTheDocument();
    expect(onImported).toHaveBeenCalledOnce();
    expect(Object.keys(vi.mocked(api.importFiles).mock.calls[0][0])).toEqual(names);
  });

  it("shows the server's error message when the upload fails", async () => {
    vi.mocked(api.importFiles).mockRejectedValue(new Error("agents.csv is missing column(s): agent_id"));
    const { container } = render(<UploadDialog onClose={vi.fn()} onImported={vi.fn()} />);
    for (const input of container.querySelectorAll<HTMLInputElement>('input[type="file"]')) {
      await userEvent.upload(input, file("x.csv"));
    }
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("missing column(s): agent_id");
  });
});
