export const REASON_LABELS: Record<string, string> = {
  HIGH_RISK: "High or critical risk",
  ORPHANED: "Orphaned (no active owner)",
  STAGE_DISABLE: "Stage: Disable",
  STAGE_RETIRE: "Stage: Retire",
  STAGE_DATA_ISSUE: "Stage: Data issue",
};

export const reasonLabel = (code: string) => REASON_LABELS[code] ?? code;

export const BREAKDOWN_LABELS: Record<string, string> = {
  sensitivity: "Sensitivity label",
  external_sharing: "External sharing",
  authentication: "Authentication",
  write_actions: "Write actions",
  connector_tier: "Highest connector risk tier",
  orphaned: "Orphaned agent",
  blank_description: "Blank description",
};

export const breakdownLabel = (key: string) => BREAKDOWN_LABELS[key] ?? key;

export function formatTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export const yesNo = (v: boolean) => (v ? "Yes" : "No");
