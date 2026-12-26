export const STAGES = ["Active", "Notify", "Warn", "Disable", "Retire", "Exempt", "Data issue"] as const;
export const BANDS = ["Low", "Medium", "High", "Critical"] as const;
export const OWNER_STATUSES = ["Active", "Terminated", "Unknown"] as const;
export const ENVIRONMENTS = ["Production", "Test", "Development"] as const;

export interface Summary {
  as_of_date: string;
  rows_in_file: number;
  duplicate_rows_removed: number;
  agents_in_register: number;
  stage_counts: Record<string, number>;
  risk_band_counts: Record<string, number>;
  average_risk_score: number;
  orphaned_agents: number;
  review_queue_size: number;
  review_queue_top_10: string[];
  notifications_by_stage: Record<string, number>;
  notifications_to_governance_mailbox: number;
  total_allocated_credits: number;
  reclaimable_credits: number;
  reclaimable_usd: number;
  issue_counts: Record<string, number>;
  exemption_issue_counts: Record<string, number>;
  valid_exemptions: number;
}

export interface AgentRow {
  agent_id: string;
  agent_name: string;
  owner_email: string | null;
  environment: string;
  owner_status: string;
  is_orphaned: boolean;
  stage: string;
  risk_score: number;
  risk_band: string;
  days_inactive: number | null;
  issue_count: number;
  in_review_queue: boolean;
  current_decision: string | null;
}

export interface AgentPage {
  items: AgentRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface AgentQuery {
  stage?: string;
  band?: string;
  owner_status?: string;
  environment?: string;
  q?: string;
  sort: string;
  order: "asc" | "desc";
  page: number;
  page_size: number;
}

export interface ImportResult {
  import_run_id: number;
  as_of_date: string;
  rows_in_file: number;
  duplicate_rows_removed: number;
  agents_in_register: number;
  employees_loaded: number;
  connectors_loaded: number;
  exemption_rows: number;
  valid_exemptions: number;
  exemption_issue_counts: Record<string, number>;
  issue_counts: Record<string, number>;
}

export interface DecisionRow {
  id: number;
  decision: "Keep" | "Disable" | "Retire";
  note: string | null;
  reviewer: string;
  decided_at: string;
}

export interface QueueItem {
  queue_rank: number;
  agent_id: string;
  agent_name: string;
  owner_email: string | null;
  owner_status: string;
  stage: string;
  risk_band: string;
  risk_score: number;
  days_inactive: number | null;
  reasons: string[];
}

export interface AgentDetail {
  agent_id: string;
  agent_name: string;
  description: string | null;
  owner_email: string | null;
  environment: string;
  created_date: string | null;
  last_modified_date: string | null;
  last_used_date: string | null;
  sensitivity_label: string;
  external_sharing: boolean;
  authentication: string;
  write_actions: boolean;
  data_sources: string[];
  highest_connector_tier: string;
  allocated_credits: number;
  exported_at: string;
  owner_status: string;
  is_orphaned: boolean;
  last_activity_date: string | null;
  days_inactive: number | null;
  stage: string;
  exemption_expires_on: string | null;
  risk_score: number;
  risk_band: string;
  score_breakdown: Record<string, number>;
  notice_recipients: string[];
  queue_reasons: string[];
  in_review_queue: boolean;
  queue_rank: number | null;
  issues: string[];
  owner: {
    name: string;
    department: string;
    employment_status: string;
    termination_date: string | null;
    manager_email: string | null;
    manager_name: string | null;
    manager_status: string | null;
  } | null;
  exemptions: { exemption_id: string; reason: string; approved_by: string; expires_on: string | null; status: string }[];
  decisions: DecisionRow[];
  current_decision: DecisionRow | null;
}
