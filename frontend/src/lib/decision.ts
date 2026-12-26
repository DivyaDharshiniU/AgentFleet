import { useEffect, useState } from "react";

export const MIN_KEEP_NOTE = 10;
export const DECISIONS = ["Keep", "Disable", "Retire"] as const;
export type DecisionKind = (typeof DECISIONS)[number];

/** Returns a message when the decision cannot be saved yet, or null when it can. Mirrors the API rule. */
export function validateDecision(decision: string, reviewer: string, note: string): string | null {
  if (!decision) return "Choose Keep, Disable or Retire.";
  if (!reviewer.trim()) return "Enter your name.";
  if (decision === "Keep" && note.trim().length < MIN_KEEP_NOTE) {
    return `A Keep decision needs a note of at least ${MIN_KEEP_NOTE} characters (${note.trim().length}/${MIN_KEEP_NOTE}).`;
  }
  return null;
}

const KEY = "fleetwatch.reviewer";

/** The reviewer's name, remembered in this browser so it is typed once. */
export function useReviewerName(): [string, (v: string) => void] {
  const [name, setName] = useState(() => {
    try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; }
  });
  useEffect(() => {
    try { localStorage.setItem(KEY, name); } catch { /* storage unavailable */ }
  }, [name]);
  return [name, setName];
}
