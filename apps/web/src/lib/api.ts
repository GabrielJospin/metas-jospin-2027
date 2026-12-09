import { getAuthToken, IS_AUTH_ENABLED } from "./firebase";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type GoalCategory = "FINANCEIRO" | "SAUDE" | "ESTUDO" | "OUTROS";
export type PeriodType = "ANUAL" | "TRIMESTRAL" | "CUSTOM";

export interface GoalCheckin {
  checkin_id: string;
  goal_id: string;
  checkin_date: string;
  value_delta: number | null;
  value_absolute: number | null;
  title: string | null;
  notes: string | null;
}

export interface Goal {
  goal_id: string;
  title: string;
  category: GoalCategory;
  period_type: PeriodType;
  start_date: string;
  end_date: string;
  metric_type: "automatic_bq" | "manual_checkin";
  metric_key: string | null;
  target_value: number;
  current_value: number;
  unit: string;
  direction: "higher_is_better" | "lower_is_better" | "stay_under";
  notes: string | null;
  progress_pct: number;
  usage_pct?: number | null;
  remaining: number;
  achieved: boolean;
  recent_checkins?: GoalCheckin[];
}

export interface DashboardOverview {
  backend_mode: string;
  gcp_project_id: string;
  current_year: number;
  selected_year: number;
  available_years: number[];
  goals: Goal[];
  all_goals: Goal[];
  pillars: Record<
    GoalCategory,
    { count: number; avg_progress_pct: number; achieved_count: number }
  >;
  pl_totals: {
    net_revenue: number;
    costs: number;
    ebitda: number;
    ebitda_margin: number;
  };
  latest_balance_sheet: BalanceMonthlySummary | null;
  asset_groups_count: number;
}

export interface PLCategoryRow {
  pl_group: "RECEITA" | "CUSTO";
  pl_category: string;
  monthly: Record<string, number>;
  total_annual: number;
  monthly_avg: number;
}

export interface PLResponse {
  year: number;
  available_years: number[];
  months: string[];
  revenues: PLCategoryRow[];
  costs: PLCategoryRow[];
  monthly_summary: Array<{
    competence_month: string;
    net_revenue: number;
    costs: number;
    ebitda: number;
    ebitda_margin: number;
  }>;
  totals: {
    net_revenue: number;
    costs: number;
    ebitda: number;
    ebitda_margin: number;
  };
}

export interface BalanceAccount {
  account_id: string;
  group_id: string;
  account_name: string;
  institution: string | null;
  currency: "BRL" | "USD" | "EUR";
  display_order: number;
  monthly: Record<string, { original: number; brl: number }>;
}

export interface AssetGroup {
  group_id: string;
  group_name: string;
  nature: "ATIVO" | "PASSIVO";
  default_currency: "BRL" | "USD" | "EUR";
  color_hex: string;
  display_order: number;
  accounts: BalanceAccount[];
  subtotals: Record<string, { original: number; brl: number }>;
}

export interface BalanceMonthlySummary {
  competence_month: string;
  fx_usd_brl: number | null;
  total_assets_brl: number;
  total_liabilities_brl: number;
  net_worth_brl: number;
  monthly_delta_brl: number;
  monthly_delta_pct: number;
  solvency_ratio: number | null;
  ebitda_to_net_pat: number | null;
  costs_to_pat: number | null;
  roe_monthly: number;
  ebitda_to_net_pat_12m: number | null;
  costs_to_pat_12m: number | null;
  roe_12m: number;
}

export interface BalanceSheetResponse {
  months: string[];
  groups: AssetGroup[];
  monthly_summary: BalanceMonthlySummary[];
  latest: BalanceMonthlySummary | null;
}

export interface InsightsResponse {
  year: number;
  source: "gemini" | "deterministic_fallback";
  model: string;
  generated_at: string;
  executive_summary: string;
  highlights: string[];
  alerts: string[];
  recommendations: string[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const authHeaders: Record<string, string> = {};
  if (IS_AUTH_ENABLED) {
    const token = await getAuthToken();
    if (token) {
      authHeaders["Authorization"] = `Bearer ${token}`;
    }
  }
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`API ${res.status}: ${detail}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  getOverview: (year?: number) =>
    request<DashboardOverview>(
      year ? `/api/dashboard/overview?year=${year}` : "/api/dashboard/overview"
    ),
  getPL: (year?: number) =>
    request<PLResponse>(year ? `/api/pl?year=${year}` : "/api/pl"),
  getInsights: (year?: number) =>
    request<InsightsResponse>(year ? `/api/insights?year=${year}` : "/api/insights"),
  upsertPLEntry: (payload: {
    competence_month: string;
    pl_group: "RECEITA" | "CUSTO";
    pl_category: string;
    amount_brl: number;
    notes?: string;
  }) =>
    request("/api/pl/entries", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBalanceSheet: () => request<BalanceSheetResponse>("/api/balance-sheet"),
  createAssetGroup: (payload: {
    group_name: string;
    nature: "ATIVO" | "PASSIVO";
    default_currency: "BRL" | "USD" | "EUR";
    color_hex: string;
  }) =>
    request("/api/balance-sheet/groups", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createBalanceAccount: (payload: {
    group_id: string;
    account_name: string;
    institution?: string;
    currency: "BRL" | "USD" | "EUR";
  }) =>
    request("/api/balance-sheet/accounts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  upsertBalanceSnapshots: (payload: {
    competence_month: string;
    fx_usd_brl: number;
    fx_eur_brl: number;
    entries: Array<{ account_id: string; amount_original: number }>;
  }) =>
    request("/api/balance-sheet/snapshots", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createGoal: (payload: Omit<Goal, "goal_id" | "progress_pct" | "remaining" | "achieved" | "recent_checkins">) =>
    request<Goal>("/api/goals", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  addCheckin: (
    goalId: string,
    payload: {
      checkin_date: string;
      value_delta?: number;
      value_absolute?: number;
      title?: string;
      notes?: string;
    }
  ) =>
    request(`/api/goals/${goalId}/checkins`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteGoal: (goalId: string) =>
    request<void>(`/api/goals/${goalId}`, { method: "DELETE" }),
};
