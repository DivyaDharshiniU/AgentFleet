import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { DecisionRow } from "../api/types";
import { validateDecision } from "../lib/decision";
import { DecisionForm } from "./DecisionForm";
import { DecisionHistory } from "./DecisionHistory";
import { QuickDecision } from "./QuickDecision";

describe("validateDecision", () => {
  it("requires a decision and a reviewer name", () => {
    expect(validateDecision("", "Ann", "")).toMatch(/Choose/);
    expect(validateDecision("Retire", "  ", "")).toMatch(/name/);
    expect(validateDecision("Retire", "Ann", "")).toBeNull();
    expect(validateDecision("Disable", "Ann", "x")).toBeNull();
  });

  it("requires 10 characters after trimming for Keep", () => {
    expect(validateDecision("Keep", "Ann", "123456789")).toMatch(/10 characters/);
    expect(validateDecision("Keep", "Ann", "   123456789   ")).toMatch(/9\/10/);
    expect(validateDecision("Keep", "Ann", "1234567890")).toBeNull();
  });
});

describe("DecisionForm", () => {
  async function fill(name = "Ann") {
    await userEvent.type(screen.getByLabelText("Your name"), name);
  }

  it("keeps Save disabled until a decision and name are given", async () => {
    render(<DecisionForm onSubmit={vi.fn()} />);
    const save = screen.getByRole("button", { name: "Save decision" });
    expect(save).toBeDisabled();
    await fill();
    expect(save).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Retire"));
    expect(save).toBeEnabled();
  });

  it("keeps Save disabled for Keep until the note has 10 characters", async () => {
    render(<DecisionForm onSubmit={vi.fn()} />);
    await fill();
    await userEvent.click(screen.getByLabelText("Keep"));
    const save = screen.getByRole("button", { name: "Save decision" });
    const note = screen.getByLabelText(/^Note/);
    await userEvent.type(note, "too short");
    expect(save).toBeDisabled();
    expect(screen.getByRole("note")).toHaveTextContent("9/10");
    await userEvent.type(note, "!");
    expect(save).toBeEnabled();
  });

  it("submits the trimmed values and clears the form", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<DecisionForm onSubmit={onSubmit} />);
    await fill("  Ann  ");
    await userEvent.click(screen.getByLabelText("Keep"));
    await userEvent.type(screen.getByLabelText(/^Note/), "  needed for audit  ");
    await userEvent.click(screen.getByRole("button", { name: "Save decision" }));
    expect(onSubmit).toHaveBeenCalledWith({ decision: "Keep", reviewer: "Ann", note: "needed for audit" });
    expect(screen.getByLabelText(/^Note/)).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save decision" })).toBeDisabled();
  });

  it("shows the server error and keeps the input when saving fails", async () => {
    render(<DecisionForm onSubmit={vi.fn().mockRejectedValue(new Error("agent not found"))} />);
    await fill();
    await userEvent.click(screen.getByLabelText("Disable"));
    await userEvent.click(screen.getByRole("button", { name: "Save decision" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("agent not found");
    expect(screen.getByLabelText("Disable")).toBeChecked();
  });
});

describe("QuickDecision", () => {
  it("disables all actions until the reviewer name is entered", () => {
    render(<QuickDecision agentId="AGT-1" reviewer="" onSubmit={vi.fn()} />);
    for (const name of ["Keep AGT-1", "Disable AGT-1", "Retire AGT-1"]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
    }
  });

  it("records Disable and Retire straight away", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<QuickDecision agentId="AGT-1" reviewer=" Ann " onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Retire AGT-1" }));
    expect(onSubmit).toHaveBeenCalledWith({ decision: "Retire", reviewer: "Ann", note: undefined });
  });

  it("opens a note box for Keep and enables Save at 10 characters", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<QuickDecision agentId="AGT-1" reviewer="Ann" onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Keep AGT-1" }));
    const save = screen.getByRole("button", { name: "Save keep for AGT-1" });
    expect(save).toBeDisabled();
    const note = screen.getByRole("textbox");
    await userEvent.type(note, "123456789");
    expect(save).toBeDisabled();
    await userEvent.type(note, "0");
    expect(save).toBeEnabled();
    await userEvent.click(save);
    expect(onSubmit).toHaveBeenCalledWith({ decision: "Keep", reviewer: "Ann", note: "1234567890" });
  });

  it("closes the Keep note box on Cancel without saving", async () => {
    const onSubmit = vi.fn();
    render(<QuickDecision agentId="AGT-1" reviewer="Ann" onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Keep AGT-1" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(onSubmit).not.toHaveBeenCalled();
  });
});

describe("DecisionHistory", () => {
  const rows: DecisionRow[] = [
    { id: 1, decision: "Keep", note: "audit season", reviewer: "Ann", decided_at: "2026-12-01T10:00:00Z" },
    { id: 3, decision: "Retire", note: null, reviewer: "Cy", decided_at: "2026-12-03T10:00:00Z" },
    { id: 2, decision: "Disable", note: null, reviewer: "Bo", decided_at: "2026-12-02T10:00:00Z" },
  ];

  it("lists decisions newest first and marks only the newest as current", () => {
    render(<DecisionHistory decisions={rows} />);
    const items = screen.getAllByRole("listitem");
    expect(items.map((li) => li.querySelector("strong")?.textContent)).toEqual(["Retire", "Disable", "Keep"]);
    expect(screen.getAllByText("current")).toHaveLength(1);
    expect(items[0]).toHaveTextContent("current");
    expect(items[2]).toHaveTextContent("audit season");
  });

  it("says so when there are no decisions", () => {
    render(<DecisionHistory decisions={[]} />);
    expect(screen.getByText("No decisions recorded yet.")).toBeInTheDocument();
  });
});
