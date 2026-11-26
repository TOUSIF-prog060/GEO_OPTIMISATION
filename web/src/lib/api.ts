// Typed client for the Python API (proxied at /api by next.config.ts).
// Every request carries the Supabase session token and the chosen workspace.
import { readLocal } from "@/lib/local-store";
import { accessToken } from "@/lib/supabase";

export type Provider = { name: string; model: string; enabled: boolean; has_key: boolean };

export type Status = {
  db: { ok: boolean; message: string };
  project: { name: string; market: string; target: string; competitors: string[] };
  providers: Provider[];
  analysis: { model: string; has_key: boolean };
};

export type HistoryRow = {
  run_id: string;
  provider: string;
  started_at: string;
  brand: string;
  is_target: boolean;
  n_responses: number;
  mention_rate: number | null;
  share_of_voice: number | null;
  avg_rank: number | null;
  citation_share: number | null;
  positive_rate: number | null;
};

export type Kpi = {
  provider: string;
  brand: string;
  value: number | null;
  delta: number | null;
  n_responses: number;
};

export type CategoryRow = {
  provider: string;
  brand: string;
  is_target: boolean;
  category: string;
  n_responses: number;
  mention_rate: number | null;
};

export type OpsRow = {
  run_id: string;
  provider: string;
  run_type: string;
  status: string;
  started_at: string;
  calls: number;
  errors: number;
  cost_usd: number | null;
  avg_latency_ms: number | null;
};

export type Overview = {
  counts: Record<string, number>;
  history: HistoryRow[];
  kpis: Kpi[];
  sov: Kpi[];
  leaders: Record<string, string>;
  categories: CategoryRow[];
  top_opportunities: {
    title: string;
    gap_type: string;
    priority_score: number | null;
    effort: string | null;
    review: string | null;
  }[];
  ops: OpsRow[];
};

export type PromptRow = {
  prompt_id: string;
  text: string;
  category: string;
  intent: string;
  language: string;
};

export type Panel = { version: string; prompts: PromptRow[] };

export type DiscoveryPlan = {
  panel_version: string;
  n_prompts: number;
  providers: string[];
  repeats: number;
  n_calls: number;
  missing_keys: string[];
};

export type Run = {
  run_id: string;
  provider: string;
  model: string;
  panel_version: string;
  run_type: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  n_responses: number;
  n_errors: number;
  cost_usd: number | null;
  avg_latency_ms?: number | null;
  diagnosed: boolean;
};

export type VisibilityRow = {
  brand: string;
  is_target: boolean;
  category: string;
  n_responses: number;
  mention_rate: number | null;
  share_of_voice: number | null;
  avg_rank: number | null;
  citation_share: number | null;
  positive_rate: number | null;
};

export type SourceRow = {
  category: string;
  domain: string;
  domain_type: string | null;
  n_citations: number;
  citation_share: number | null;
};

export type VisibilityPayload = {
  visibility: VisibilityRow[];
  sources: SourceRow[];
  repeatability: {
    brand: string;
    n_prompts: number;
    agreement_rate: number | null;
    mean_within_prompt_sd: number | null;
  }[];
  accuracy: {
    subject: string;
    attribute: string;
    n_checked: number;
    n_match: number;
    n_mismatch: number;
    n_not_mentioned: number;
    n_unverifiable: number;
    accuracy_rate: number | null;
  }[];
  products: {
    product_name: string;
    maker: string;
    category: string;
    n_responses: number;
    avg_rank: number | null;
  }[];
};

export type Mention = {
  brand: string;
  is_target: boolean;
  rank: number | null;
  sentiment: string | null;
  recommended: boolean | null;
};

export type ResponseRow = {
  response_id: string;
  repeat_no: number;
  provider: string;
  prompt_id: string;
  prompt: string;
  category: string;
  intent: string;
  answer_text: string | null;
  error: string | null;
  latency_ms: number | null;
  cost_usd: number | null;
  citations: { url: string; domain: string }[];
  mentions: Mention[];
};

export type Opportunity = {
  opportunity_id: string;
  run_id: string;
  gap_type: string;
  category: string | null;
  title: string;
  rationale: string | null;
  validation_approach: string | null;
  severity: number | null;
  confidence: number | null;
  effort: string | null;
  priority_score: number | null;
  status: string;
  metric_name: string | null;
  target_value: number | null;
  benchmark_value: number | null;
  n_evidence: number;
  recommendation_id: string | null;
  action: string | null;
  rec_status: string | null;
  reviewed_by: string | null;
  review_notes: string | null;
  created_at: string;
};

export type Evidence = { response_id: string; provider: string; prompt: string; answer: string };

export type Variant = {
  variant_id: string;
  opportunity_id: string;
  opportunity: string;
  version: number;
  title: string;
  content_type: string | null;
  body: string;
  status: string;
  generated_by: string | null;
  grounded: boolean | null;
  grounding: Record<string, unknown> | null;
  reviewed_by: string | null;
  review_notes: string | null;
  created_at: string;
};

export type Knowledge = {
  stats: { documents: number; chunks: number };
  local_docs: { doc_id: string; title: string; source_url: string; verified_at: string }[];
  error: string | null;
};

export type AgentRun = {
  thread_id: string;
  status: string;
  last_node: string | null;
  summary: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
};

export type AgentDetail = {
  thread_id: string;
  status: string;
  pending: { drafts: { variant_id: string; title: string; grounded: boolean }[] }[];
  values: {
    run_ids?: string[];
    opportunity_ids?: string[];
    drafts?: { variant_id: string; title: string; grounded: boolean }[];
    report?: Record<string, unknown>;
    log?: { at: string; node: string; message: string }[];
    errors?: string[];
  };
};

export type Experiment = {
  experiment_id: string;
  status: string;
  design: string;
  hypothesis: string | null;
  n_prompts: number;
  baseline_run_id: string;
  retest_run_id: string | null;
  variant: string | null;
  variant_status: string | null;
  created_by: string | null;
  created_at: string;
  completed_at: string | null;
};

export type ExperimentResult = {
  brand: string;
  is_target: boolean;
  baseline_value: number | null;
  retest_value: number | null;
  delta: number | null;
  ci_low: number | null;
  ci_high: number | null;
  p_value: number | null;
  n_baseline: number;
  n_retest: number;
  interpretation: string | null;
};

export type ValidationSample = { sample_version: string; n_responses: number; n_labels: number };

export type PRF = {
  precision: number | null;
  recall: number | null;
  f1: number | null;
  support: number;
  n: number;
};

export type ValidationReport = {
  sample_version: string;
  labellers: string[];
  n_items: number;
  n_disagreements: number;
  kappa_mentioned: number | null;
  kappa_sentiment: number | null;
  mentioned: PRF;
  is_recommended: PRF | null;
  rank_accuracy: number | null;
  rank_n: number;
  sentiment_accuracy: number | null;
  sentiment_macro_f1: number | null;
  sentiment_n: number;
  errors: Record<string, string>[];
};

export type Job = {
  job_id: string;
  kind: string;
  params: Record<string, unknown>;
  status: "queued" | "running" | "done" | "failed";
  progress: { provider?: string; done?: number; total?: number; stage?: string };
  result: unknown;
  error: string | null;
  created_at: string;
  finished_at: string | null;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export const WORKSPACE_KEY = "bsb.workspace";

/** Listeners told when the API rejects the session (expired or signed out elsewhere). */
export const sessionExpired = new Set<() => void>();

async function authHeaders(): Promise<Record<string, string>> {
  const h: Record<string, string> = {};
  const token = await accessToken();
  if (token) h.authorization = `Bearer ${token}`;
  const ws = readLocal(WORKSPACE_KEY);
  if (ws) h["x-workspace-id"] = ws;
  return h;
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { "content-type": "application/json", ...(await authHeaders()), ...(init?.headers ?? {}) },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Can't reach the API. Start it with: uvicorn src.api.main:app --port 8000");
  }
  if (res.status === 401) sessionExpired.forEach((l) => l());
  return res;
}

/** Download a file the API serves (it needs the session header, so a plain link won't do). */
export async function downloadFile(path: string, filename: string) {
  const res = await send(path);
  if (!res.ok) throw new ApiError(res.status, res.status === 404 ? "File not found" : res.statusText);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await send(path, init);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* body was not JSON */
    }
    if (res.status === 500 && !detail) detail = "The API returned an error. Check its terminal.";
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body ?? {}) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

// Accounts (src/accounts). Roles: viewer reads, editor runs and approves, owner manages people.
export type Role = "viewer" | "editor" | "owner";
export type WorkspaceSummary = { workspace_id: string; name: string; slug: string; org_name: string; role: Role };
export type Me = {
  user: { user_id: string; email: string; email_verified: boolean };
  workspaces: WorkspaceSummary[];
  accepted_invitations: string[];
};
/** A tracked brand. Each workspace has exactly one target (yours) plus competitors. */
export type Brand = { name: string; is_target: boolean; aliases: string[] };
export type NewWorkspace = { name: string; market: string; language: string; brands: Brand[] };
export type Member = { user_id: string; email: string; role: Role; created_at: string };
export type Invitation = { email: string; role: Role; invited_by: string; created_at: string };
export type Members = { members: Member[]; invitations: Invitation[]; your_role: Role };

// Visibility models (src/modelling): latest training runs, read from reports/models.
export type ModelSummary = {
  model: string;
  pr_auc_mean: number | null;
  pr_auc_sd: number | null;
  f1_mean: number;
  brier_mean: number;
  n_folds: number;
  n_runs: number;
  wins_vs_baseline: number | null;
};

export type OddsRatio = { term: string; odds_ratio: number; ci_low: number; ci_high: number; p_value: number };

export type FactorRate = {
  factor: string;
  level: string;
  n: number;
  positives: number;
  rate: number;
  ci_low: number | null;
  ci_high: number | null;
};

export type CellRate = {
  engine: string;
  question_type: string;
  n: number;
  positives: number;
  rate: number;
  ci_low: number | null;
  ci_high: number | null;
};

export type ModelRun = {
  run: string;
  created: number;
  dataset: {
    source_file: string;
    sha256: string;
    target: string;
    analysis_set: string;
    n_rows: number;
    n_used: number;
    n_positive: number;
    n_groups: number;
    excluded: Record<string, number>;
    reader_vs_sheet_agreement: number | null;
  };
  factors: string[];
  reference_levels: Record<string, string>;
  n_columns: number;
  positives_per_column: number;
  warnings: string[];
  summary: ModelSummary[];
  m1_c: number | null;
  prevalence: number;
  factor_rates: FactorRate[];
  chosen: string;
  choice_reason: string;
  odds_ratios: OddsRatio[];
  importances: { factor: string; pr_auc_drop: number; sd: number }[];
  baseline_cells: CellRate[];
  mlflow_run_id: string | null;
};

export type ModelInsights = {
  main: ModelRun | null;
  strict: ModelRun | null;
  robustness: { status: "no_run" | "unchecked" | "agrees" | "disagrees"; note: string; same_data?: boolean };
};
