import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { AgentRow } from "../api/types";
import { AgentTable } from "./AgentTable";
import { Filters, NO_FILTERS } from "./Filters";
import { Pagination } from "./Pagination";

const row = (over: Partial<AgentRow>): AgentRow => ({
  agent_id: "AGT-0001", agent_name: "Alpha", owner_email: "a@x.com", environment: "Test",
  owner_status: "Active", is_orphaned: false, stage: "Active", risk_score: 10, risk_band: "Low",
  days_inactive: 3, issue_count: 2, in_review_queue: false, current_decision: null, ...over,
});

function renderTable(items: AgentRow[], onSort = vi.fn(), sort = "agent_id", order: "asc" | "desc" = "asc") {
  render(
    <MemoryRouter>
      <AgentTable items={items} sort={sort} order={order} onSort={onSort} />
    </MemoryRouter>,
  );
  return onSort;
}

describe("AgentTable", () => {
  it("shows owner status, stage, score, band and issue count for each agent", () => {
    renderTable([row({}), row({ agent_id: "AGT-0002", agent_name: "Beta", owner_status: "Terminated",
      stage: "Retire", risk_score: 88, risk_band: "Critical", issue_count: 5 })]);
    const beta = screen.getByRole("row", { name: /AGT-0002/ });
    for (const text of ["Beta", "Terminated", "Retire", "88", "Critical", "5"]) {
      expect(beta).toHaveTextContent(text);
    }
    expect(screen.getByRole("link", { name: "AGT-0001" })).toHaveAttribute("href", "/agents/AGT-0001");
  });

  it("asks to sort when a header is clicked", async () => {
    const onSort = renderTable([row({})]);
    await userEvent.click(screen.getByRole("button", { name: /^Score/ }));
    expect(onSort).toHaveBeenCalledWith("risk_score");
  });

  it("marks the sorted column for assistive technology", () => {
    renderTable([row({})], vi.fn(), "risk_score", "desc");
    expect(screen.getByRole("columnheader", { name: /Score/ })).toHaveAttribute("aria-sort", "descending");
    expect(screen.getByRole("columnheader", { name: /Stage/ })).toHaveAttribute("aria-sort", "none");
  });
});

describe("Filters", () => {
  it("reports the chosen stage", async () => {
    const onChange = vi.fn();
    render(<Filters values={NO_FILTERS} onChange={onChange} />);
    await userEvent.selectOptions(screen.getByLabelText("Stage"), "Retire");
    expect(onChange).toHaveBeenCalledWith({ ...NO_FILTERS, stage: "Retire" });
  });

  it("reports typed search text", async () => {
    const onChange = vi.fn();
    render(<Filters values={NO_FILTERS} onChange={onChange} />);
    await userEvent.type(screen.getByLabelText("Search"), "x");
    expect(onChange).toHaveBeenLastCalledWith({ ...NO_FILTERS, q: "x" });
  });

  it("offers Clear filters only when a filter is set, and clears them all", async () => {
    const onChange = vi.fn();
    const { rerender } = render(<Filters values={NO_FILTERS} onChange={onChange} />);
    expect(screen.queryByRole("button", { name: "Clear filters" })).toBeNull();
    rerender(<Filters values={{ ...NO_FILTERS, band: "High" }} onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(onChange).toHaveBeenCalledWith(NO_FILTERS);
  });
});

describe("Pagination", () => {
  it("shows the range and disables Previous on the first page", () => {
    render(<Pagination page={1} pageSize={25} total={60} onPage={vi.fn()} />);
    expect(screen.getByText("1–25 of 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByText("Page 1 of 3")).toBeInTheDocument();
  });

  it("disables Next on the last page and pages forward", async () => {
    const onPage = vi.fn();
    const { rerender } = render(<Pagination page={2} pageSize={25} total={60} onPage={onPage} />);
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onPage).toHaveBeenCalledWith(3);
    rerender(<Pagination page={3} pageSize={25} total={60} onPage={onPage} />);
    expect(screen.getByText("51–60 of 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("handles no results", () => {
    render(<Pagination page={1} pageSize={25} total={0} onPage={vi.fn()} />);
    expect(screen.getByText("0–0 of 0")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });
});
