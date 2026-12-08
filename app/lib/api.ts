// Shared API types + fetch helpers for the Grant Evaluation frontend.
export interface PredictResult {
  text_prob: number;
  abstract_quality: number;
  funding_appropriateness: number;
  has_publications: boolean;
  successful_grants: number;
  boosts: {
    publications: number;
    successful_grants: number;
    abstract_quality: number;
    funding_appropriateness: number;
  };
  boost_total: number;
  final_prob: number;
  verdict: "VERY HIGH" | "HIGH" | "MODERATE" | "LOW";
  contributions_pct: Record<string, number>;
  missing_keywords: string[];
  improvement_points: string[];
  quick_wins: string[];
  suggested_abstract: string | null;
  researcher_name: string;
  institution: string;
}

export interface Phase {
  id: number;
  project_id: number;
  phase_name: string;
  allocated_budget: number;
  start_date: string;
  end_date: string;
  status: string;
}

export interface Project {
  id: number;
  title: string;
  abstract: string;
  researcher_name: string;
  institution: string;
  total_budget: number;
  start_date: string;
  end_date: string;
  status: string;
  predicted_acceptance: number;
  created_at: string;
  phases?: Phase[];
}

export interface ProjectUpdate {
  id: number;
  project_id: number;
  phase_id: number;
  phase_name: string;
  update_text: string;
  progress_percentage: number;
  budget_used: number;
  update_date: string;
}

export interface BudgetInfo {
  total_budget: number;
  total_used: number;
  remaining: number;
  utilization_percent: number;
  by_phase: { phase_name: string; allocated_budget: number; used: number }[];
}

export interface Issue {
  type: string;
  severity: "high" | "medium";
  message: string;
}

export interface ReportsSummary {
  total_projects: number;
  active_projects: number;
  completed_projects: number;
  total_budget: number;
  total_used: number;
  total_utilization_percent: number;
  status_counts: Record<string, number>;
  budget_by_project: {
    project: string;
    utilization_percent: number;
    status: string;
  }[];
  issues: { project: string; type: string; severity: string; message: string }[];
  issues_by_type: Record<string, number>;
}

export async function apiPost<T>(path: string, payload: unknown): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  if (!res.ok) {
    throw new Error(body.error || `Request failed (${res.status})`);
  }
  return body as T;
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(path);
  const body = await res.json();
  if (!res.ok) {
    throw new Error(body.error || `Request failed (${res.status})`);
  }
  return body as T;
}

export const fmtPct = (x: number) => `${(x * 100).toFixed(2)}%`;
export const fmtMoney = (x: number) =>
  "$" + (x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Proposal details carried from Predict → Setup (mirrors st.session_state). */
export const PROPOSAL_KEY = "grant-eval-proposal";
/** Suggested abstract + the fields needed to reload it into a new prediction. */
export const SUGGESTED_KEY = "grant-eval-suggested";
